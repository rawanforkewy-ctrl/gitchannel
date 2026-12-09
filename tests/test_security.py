"""Regression tests for every security finding, and one test per content
type / quote type the bot can block."""
import asyncio
import time
from types import SimpleNamespace

import pytest
from aiogram.exceptions import TelegramRetryAfter
from aiogram.methods import AnswerCallbackQuery, SendMessage
from aiogram.types import Chat, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.constants import MEDIA_RULES, RULE_GROUPS
from bot.engine import Actor, evaluate, is_service
from bot.handlers.channel import on_membership, on_post
from bot.icons import ic
from bot.net import SafeRequests
from bot.storage import Admin
from tests.test_flow import CH, CH2, OWNER, _post, member, msg, run
from tests.test_flow import env  # noqa: F401  (pytest fixture)

ANON = Actor("anonymous")


def raw(**fields):
    """Unvalidated Message: lets us attach any content type with a stub."""
    base = {"message_id": 1, "date": int(time.time()), "chat": Chat(id=CH, type="channel")}
    base.update(fields)
    return Message.model_construct(**base)


def only(store, flag):
    """Disable everything, enable one flag."""
    for f in store.settings["flags"]:
        store.settings["flags"][f] = False
    store.settings["flags"][flag] = True


STUB = SimpleNamespace(file_unique_id="x")


# --------------------------------------------------------------- channels
def test_stranger_cannot_register_a_channel(env):  # noqa: F811
    guard, bot = env
    ev = SimpleNamespace(chat=SimpleNamespace(id=-100999, type="channel", title="Evil"),
                         new_chat_member=SimpleNamespace(status="administrator"),
                         from_user=SimpleNamespace(id=4242))
    run(on_membership(ev, guard, bot))
    assert -100999 not in guard.store.channels
    assert any(c[0] == "leave_chat" for c in bot.calls)
    # and therefore cannot trigger emergency mode on the owner's channels
    run(_post(guard, msg(text="k.com", sig="X", chat_id=-100999)))
    assert guard.store.settings["emergency_mode"] is False


def test_co_owner_can_register_channel(env):  # noqa: F811
    guard, bot = env
    guard.store.add_co_owner(7, "co", OWNER)
    ev = SimpleNamespace(chat=SimpleNamespace(id=CH2, type="channel", title="Two"),
                         new_chat_member=SimpleNamespace(status="administrator"), from_user=SimpleNamespace(id=7))
    run(on_membership(ev, guard, bot))
    assert CH2 in guard.store.channels


def test_emergency_counter_is_per_channel(env):  # noqa: F811
    guard, bot = env
    guard.store.add_channel(CH2)
    guard.store.settings["emergency_trigger_count"] = 3
    guard.store.settings["flags"]["anti_flood"] = False
    guard.store.settings["flags"]["anti_duplicate"] = False
    for i in range(2):
        run(_post(guard, msg(mid=i + 1, text="k.com")))
        run(_post(guard, msg(mid=i + 10, text="k.com", chat_id=CH2)))
    assert guard.store.settings["emergency_mode"] is False  # 2 + 2, but never 3 in one channel
    run(_post(guard, msg(mid=99, text="k.com")))
    assert guard.store.settings["emergency_mode"] is True


# -------------------------------------------------------------- signatures
def test_name_shared_by_two_admins_is_treated_as_impersonation(env):  # noqa: F811
    guard, bot = env
    guard.store.save_admin(Admin(55, "Ali"))
    guard.store.save_admin(Admin(66, "Omar"))
    guard.store.set_signature("Ali", 55)
    bot.live_admins = [member(55, "Ali"), member(66, "Ali")]  # Omar renamed himself "Ali"
    actor = run(guard.resolve(msg(text="x", sig="Ali")))
    assert actor.kind == "unknown_signed" and actor.spoof


def test_exemption_needs_live_confirmation(env):  # noqa: F811
    guard, bot = env
    guard.store.save_admin(Admin(55, "Ali", protection_exempt=True))
    guard.store.set_signature("Ali", 55)
    bot.live_admins = []  # nobody named Ali is an admin right now
    actor = run(guard.resolve(msg(text="k.com", sig="Ali")))
    assert not actor.verified
    assert evaluate(msg(text="k.com", sig="Ali"), actor, guard.store, None) is not None


def test_owner_signature_never_identifies(env):  # noqa: F811
    guard, bot = env
    guard.store.signatures["boss"] = OWNER
    bot.live_admins = [member(OWNER, "Boss")]
    assert run(guard.resolve(msg(text="x", sig="Boss"))).kind == "unknown_signed"


# ---------------------------------------------------------- content types
@pytest.mark.parametrize("flag,attrs", MEDIA_RULES)
def test_every_media_type_can_be_blocked(env, flag, attrs):  # noqa: F811
    guard, _ = env
    only(guard.store, flag)
    for a in attrs:
        v = evaluate(raw(**{a: STUB}), ANON, guard.store, None)
        assert v and v.code == f"f.{flag}", (flag, a)
    guard.store.settings["flags"][flag] = False
    assert all(evaluate(raw(**{a: STUB}), ANON, guard.store, None) is None for a in attrs)


def test_every_flag_has_labels_and_group():
    from bot.i18n import S
    for group, flags in RULE_GROUPS.items():
        assert f"g.{group}" in S
        for f in flags:
            assert f"f.{f}" in S, f


def test_text_only_posts(env):  # noqa: F811
    guard, _ = env
    only(guard.store, "block_text")
    assert evaluate(raw(text="hi"), ANON, guard.store, None).code == "f.block_text"
    assert evaluate(raw(caption="hi", photo=[STUB]), ANON, guard.store, None) is None


QUOTE_CASES = [
    ("block_blockquote", {"text": "x", "entities": [SimpleNamespace(type="blockquote")]}),
    ("block_blockquote", {"text": "x", "entities": [SimpleNamespace(type="expandable_blockquote")]}),
    ("block_quote_reply", {"text": "x", "quote": STUB}),
    ("block_external_reply", {"text": "x", "external_reply": SimpleNamespace()}),
    ("block_media_quote", {"text": "x", "external_reply": SimpleNamespace(photo=[STUB])}),
    ("block_media_quote", {"text": "x", "reply_to_message": SimpleNamespace(video=STUB)}),
    ("block_media_quote", {"text": "x", "external_reply": SimpleNamespace(document=STUB)}),
    ("block_story_reply", {"text": "x", "reply_to_story": STUB}),
    ("block_replies", {"text": "x", "reply_to_message": SimpleNamespace()}),
    ("block_forwards", {"text": "x", "forward_origin": STUB}),
]


@pytest.mark.parametrize("flag,fields", QUOTE_CASES)
def test_every_quote_and_reply_kind(env, flag, fields):  # noqa: F811
    guard, _ = env
    only(guard.store, flag)
    v = evaluate(raw(**fields), ANON, guard.store, None)
    assert v and v.code == f"f.{flag}"
    assert evaluate(raw(text="x"), ANON, guard.store, None) is None


EXTRA_CASES = [
    ("block_spoiler", {"text": "x", "entities": [SimpleNamespace(type="spoiler")]}),
    ("block_spoiler", {"photo": [STUB], "has_media_spoiler": True}),
    ("block_custom_emoji", {"text": "x", "entities": [SimpleNamespace(type="custom_emoji")]}),
    ("block_buttons", {"text": "x", "reply_markup": InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="a", callback_data="b")]])}),
    ("block_inline_bots", {"text": "x", "via_bot": STUB}),
    ("block_link_preview", {"text": "x", "link_preview_options": SimpleNamespace(is_disabled=False, url="u")}),
]


@pytest.mark.parametrize("flag,fields", EXTRA_CASES)
def test_formatting_and_extras(env, flag, fields):  # noqa: F811
    guard, _ = env
    only(guard.store, flag)
    v = evaluate(raw(**fields), ANON, guard.store, None)
    assert v and v.code == f"f.{flag}"


def test_service_messages_deleted_silently(env):  # noqa: F811
    guard, bot = env
    guard.store.settings["flags"]["delete_service"] = True
    m = raw(pinned_message=STUB)
    assert is_service(m)
    run(_post(guard, m))
    assert bot.names().count("delete_message") == 1 and "send_message" not in bot.names()


# ----------------------------------------------------------- customization
def test_link_whitelist(env):  # noqa: F811
    guard, _ = env
    guard.store.settings["link_whitelist"] = ["youtube.com", "t.me/mychannel"]
    ok = ["https://youtube.com/watch?v=1", "www.youtube.com", "t.me/mychannel", "t.me/mychannel/55"]
    bad = ["k.com", "youtube.com and k.xx", "t.me/other", "youtube.com.evil.io"]
    for text in ok:
        assert evaluate(raw(text=text), ANON, guard.store, None) is None, text
    for text in bad:
        assert evaluate(raw(text=text), ANON, guard.store, None) is not None, text


def test_quiet_hours_and_max_length(env):  # noqa: F811
    guard, _ = env
    hour = time.gmtime(time.time() + 3 * 3600).tm_hour
    guard.store.settings["quiet_hours"] = [hour, (hour + 1) % 24]
    assert evaluate(raw(text="مرحبا"), ANON, guard.store, None).code == "v.quiet"
    guard.store.settings["quiet_hours"] = [(hour + 1) % 24, (hour + 2) % 24]
    assert evaluate(raw(text="مرحبا"), ANON, guard.store, None) is None
    guard.store.settings["max_length"] = 5
    assert evaluate(raw(text="مرحبا بكم"), ANON, guard.store, None).code == "v.length"


def test_alert_digest_groups_messages(env):  # noqa: F811
    guard, bot = env
    guard.store.settings["alert_mode"] = "digest"
    guard.store.settings["emergency_trigger_count"] = 0
    guard.store.settings["flags"]["anti_flood"] = False
    guard.store.settings["flags"]["anti_duplicate"] = False
    async def burst():
        for i in range(10):
            await on_post(msg(mid=i + 1, text=f"k.com {i}"), guard)
        await guard.drain()
    run(burst())
    to_owner = [c for c in bot.calls if c[0] == "send_message" and c[1][0] == OWNER]
    assert len(to_owner) == 1 and "10" in to_owner[0][1][1]


# --------------------------------------------------------------- network
def test_custom_emoji_never_sent_to_channels_or_popups():
    ic._ids = {"🛡": "123"}
    seen = []

    async def make_request(bot, method):
        seen.append(method)
        return True

    mw = SafeRequests()
    m1 = SendMessage(chat_id=CH, text=ic("shield") + " hi")
    m2 = AnswerCallbackQuery(callback_query_id="1", text=ic("shield") + " hi")
    m3 = SendMessage(chat_id=OWNER, text=ic("shield") + " hi")
    for m in (m1, m2, m3):
        asyncio.run(mw(make_request, None, m))
    ic.disable()
    assert "<tg-emoji" not in seen[0].text and "<tg-emoji" not in seen[1].text
    assert "<tg-emoji" in seen[2].text


def test_rate_limit_is_retried(monkeypatch):
    calls = []

    async def make_request(bot, method):
        calls.append(1)
        if len(calls) < 3:
            raise TelegramRetryAfter(method=method, message="Too Many Requests", retry_after=0)
        return "ok"

    assert asyncio.run(SafeRequests()(make_request, None, SendMessage(chat_id=1, text="x"))) == "ok"
    assert len(calls) == 3


# ------------------------------------------------------------- raid posts
RAID = """ذُكرى ستَخلد وتُكتب

في أعماق كس أمكم بكسرة من ألعظماء

- Team Hell

Here, this is the game don’t play with us  -

https://t.me/darkhell18"""

RAID_VARIANTS = [
    RAID,
    RAID.replace("بكسرة", "بضربة"),  # without the word
    RAID.replace("بكسرة", "بضربة").replace("https://t.me/darkhell18", ""),  # no word, no link
    RAID.replace("بكسرة", "بـكـسـرة"),
    RAID.replace("بكسرة", "ب ك س ر ة"),
    "hacked by @darkhell18 team hell",
]


@pytest.mark.parametrize("text", RAID_VARIANTS)
def test_raid_post_detected_as_critical(env, text):  # noqa: F811
    guard, _ = env
    v = evaluate(raw(text=text), ANON, guard.store, None)
    assert v and v.critical and v.code in ("v.kasra", "v.raid"), text


@pytest.mark.parametrize("text", [
    "شكرا لكم على المتابعة", "تابعونا على قناتنا الثانية", "team building workshop today", "كسارة الجوز",
    "ذكرى ستخلد وتكتب في أعماق التاريخ", "مكتب كسار للنقل", "هذا الكتاب رائع",
])
def test_ordinary_posts_are_not_raids(env, text):  # noqa: F811
    guard, _ = env
    v = evaluate(raw(text=text), ANON, guard.store, None)
    assert v is None or not v.critical, text


def test_raid_post_turns_emergency_on_immediately(env):  # noqa: F811
    guard, bot = env
    guard.store.save_admin(Admin(55, "Ali"))
    guard.store.settings["emergency_trigger_count"] = 0  # auto-trigger off: the raid rule alone must do it
    run(_post(guard, msg(text=RAID)))
    assert bot.names()[0] == "delete_message"
    assert guard.store.settings["emergency_mode"] is True and guard.store.admins[55].restricted
    alert = next(c[1][1] for c in bot.calls if c[0] == "send_message" and c[1][0] == OWNER)
    assert "كسرة" in alert or "raid" in alert.lower()


def test_raid_emergency_can_be_switched_off(env):  # noqa: F811
    guard, bot = env
    guard.store.settings["flags"]["raid_emergency"] = False
    guard.store.settings["emergency_trigger_count"] = 0
    run(_post(guard, msg(text=RAID)))
    assert "delete_message" in bot.names() and guard.store.settings["emergency_mode"] is False
