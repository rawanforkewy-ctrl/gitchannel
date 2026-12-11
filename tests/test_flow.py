"""End-to-end flow against a fake Telegram bot (no network)."""
import asyncio
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from aiogram.types import Message

from bot.config import Config
from bot.engine import evaluate
from bot.guard import Guard
from bot.handlers.channel import on_edit, on_membership, on_post
from bot.storage import Admin, Store

CH = -100123
CH2 = -100456
OWNER = 1


class FakeBot:
    def __init__(self):
        self.calls = []
        self.live_admins = []  # what get_chat_administrators returns
        self.fail: dict[str, str] = {}  # method -> TelegramAPIError message to raise
        self.chat = SimpleNamespace(title="Chan", description="desc", username="chan", photo=None)
        self._n = 1000

    def __getattr__(self, name):
        async def call(*a, **k):
            self.calls.append((name, a, k))
            if name in self.fail:
                from aiogram.exceptions import TelegramBadRequest
                from aiogram.methods import GetMe
                raise TelegramBadRequest(method=GetMe(), message=self.fail[name])
            if name == "get_chat_administrators":
                return self.live_admins
            if name == "get_chat":
                return self.chat
            if name == "me":
                return SimpleNamespace(id=999)
            if name in ("copy_message", "send_message"):
                self._n += 1
                return SimpleNamespace(message_id=self._n)
        return call


    def names(self):
        return [c[0] for c in self.calls]


def member(uid, name, title=None):
    return SimpleNamespace(user=SimpleNamespace(id=uid, full_name=name, first_name=name), custom_title=title)


def msg(mid=1, text=None, sig=None, chat_id=CH, **extra):
    data = {"message_id": mid, "date": int(time.time()), "chat": {"id": chat_id, "type": "channel", "title": "T"}}
    if text is not None:
        data["text"] = text
    if sig:
        data["author_signature"] = sig
    data.update(extra)
    return Message.model_validate(data)


@pytest.fixture
def env(tmp_path: Path):
    cfg = Config("t", frozenset({OWNER}), CH, tmp_path / "b.db", tmp_path / "none", "INFO", "", "/tg/x", "s", 0)
    store = Store(cfg.db_path)
    bot = FakeBot()
    return Guard(bot, store, cfg), bot


def run(coro):
    return asyncio.run(coro)


async def _post(guard, m, edit=False):
    await (on_edit if edit else on_post)(m, guard)
    await guard.drain()


def test_clean_post_untouched(env):
    guard, bot = env
    run(_post(guard, msg(text="مرحبا بالجميع")))
    assert "delete_message" not in bot.names()


def test_kasra_evasion_blocked_and_toggleable(env):
    guard, bot = env
    assert guard.store.settings["flags"]["anti_kasra"] is True
    run(_post(guard, msg(text="كسـ،ـرة")))
    assert "delete_message" in bot.names()
    assert guard.store.stats["words"] == 1

    guard.store.settings["flags"]["anti_kasra"] = False
    bot.calls.clear()
    run(_post(guard, msg(mid=2, text="kasrah")))
    assert "delete_message" not in bot.names()


def test_admin_protection_exemption_bypasses_all_rules_and_persists(env):
    guard, bot = env
    admin = Admin(55, "Ali", protection_exempt=True)
    guard.store.save_admin(admin)
    guard.store.set_signature("Ali", 55)
    bot.live_admins = [member(55, "Ali")]

    run(_post(guard, msg(text="k.com", sig="Ali")))
    assert "delete_message" not in bot.names()

    from bot.content import text_fingerprint
    from bot.engine import Actor, evaluate_edit

    guard.store.remember_post(CH, 7, text_fingerprint(msg(mid=7, text="original")), None)
    edited = msg(mid=7, text="modified", sig="Ali", edit_date=int(time.time()))
    assert evaluate_edit(edited, Actor("admin", 55, verified=True), guard.store) is None
    # Not verified by the live admin list -> no exemption.
    assert evaluate_edit(edited, Actor("admin", 55), guard.store) is not None

    reopened = Store(guard.cfg.db_path)
    assert reopened.admins[55].protection_exempt


def test_added_channel_is_protected(env):
    guard, bot = env
    update = SimpleNamespace(
        chat=SimpleNamespace(id=CH2, type="channel", title="Second"),
        new_chat_member=SimpleNamespace(status="administrator"),
        from_user=SimpleNamespace(id=OWNER),
    )
    run(on_membership(update, guard, bot))

    run(_post(guard, msg(text="check k.xx", chat_id=CH2)))

    assert CH2 in guard.store.channels
    assert ("delete_message", (CH2, 1), {}) in bot.calls


def test_rights_are_applied_to_every_channel(env):
    guard, bot = env
    guard.store.add_channel(CH2)

    ok, _ = run(guard.apply_rights(55, {"can_post_messages": True}))

    assert ok
    assert {call[1][0] for call in bot.calls if call[0] == "promote_chat_member"} == {CH, CH2}


def test_link_deleted_and_owner_alerted(env):
    guard, bot = env
    run(_post(guard, msg(text="شوفوا k.xx")))
    assert bot.names()[0] == "delete_message"
    assert any(c[0] == "send_message" and c[1][0] == OWNER for c in bot.calls)
    assert guard.store.stats["links"] == 1


def test_hidden_text_link(env):
    guard, bot = env
    m = msg(text="اضغط هنا", entities=[{"type": "text_link", "offset": 0, "length": 3, "url": "https://x.y"}])
    run(_post(guard, m))
    assert "delete_message" in bot.names()


def test_owner_signature_cannot_bypass_rules(env):
    guard, bot = env
    guard.store.set_signature("Boss", OWNER)
    run(_post(guard, msg(text="k.com", sig="Boss")))
    assert "delete_message" in bot.names()

def test_owner_name_is_not_resolved_from_channel_admins(env):
    guard, _ = env

    async def admins(_chat_id):
        return [SimpleNamespace(
            user=SimpleNamespace(id=OWNER, full_name="Boss", first_name="Boss", username=None),
            custom_title=None,
        )]

    guard.bot.get_chat_administrators = admins
    actor = run(guard.resolve(msg(sig="Boss")))
    assert actor.kind == "unknown_signed" and actor.user_id is None


def test_unsigned_channel_posts_can_be_blocked(env):
    guard, bot = env
    guard.store.settings["flags"]["block_channel_posts"] = True
    run(_post(guard, msg(text="ordinary post")))
    assert "delete_message" in bot.names()


def test_signed_channel_posts_are_not_blocked_by_unsigned_post_rule(env):
    guard, bot = env
    guard.store.settings["flags"]["block_channel_posts"] = True
    run(_post(guard, msg(text="ordinary post", sig="Member")))
    assert "delete_message" not in bot.names()


def test_unknown_signature_triggers_emergency(env):
    guard, bot = env
    guard.store.save_admin(Admin(55, "Ali"))
    run(_post(guard, msg(text="k.com", sig="Stranger")))
    assert guard.store.settings["emergency_mode"] is True
    assert guard.store.admins[55].restricted
    promote = [c for c in bot.calls if c[0] == "promote_chat_member"]
    assert promote and promote[0][2]["can_post_messages"] is False


def test_identified_admin_restricted_then_restored(env):
    guard, bot = env
    guard.store.save_admin(Admin(55, "Ali", {"can_post_messages": True, "can_pin_messages": True}))
    guard.store.set_signature("Ali", 55)
    guard.store.settings["emergency_trigger_count"] = 0
    run(_post(guard, msg(text="k.com", sig="Ali")))
    assert guard.store.admins[55].restricted
    assert guard.store.settings["emergency_mode"] is False
    run(guard.set_emergency(True, OWNER, "t"))
    run(guard.set_emergency(False, OWNER, "t"))
    last = [c for c in bot.calls if c[0] == "promote_chat_member"][-1][2]
    assert last["can_pin_messages"] is True and last["can_edit_messages"] is False


def test_edit_blocked(env):
    guard, bot = env
    run(_post(guard, msg(mid=7, text="سلام")))
    run(_post(guard, msg(mid=7, text="سلام عليكم", edit_date=int(time.time())), edit=True))
    assert "delete_message" in bot.names()


def test_flood_deletes_burst(env):
    guard, bot = env
    guard.store.settings["flood_thresholds"] = [[3, 10]]
    for i in range(1, 4):
        run(_post(guard, msg(mid=i, text=f"رسالة {i}")))
    assert any(c[0] == "delete_messages" and sorted(c[1][1]) == [1, 2, 3] for c in bot.calls)


def test_seed_import(tmp_path):
    store = Store(tmp_path / "s.db")
    assert store.is_empty()
    store.import_seed({"settings": {"english_mode": "delete_all", "flags": {"block_gif": False}},
                       "admins": [{"user_id": 9, "rights": {"can_post_messages": True}, "restricted": True,
                                   "signature": "Zed"}],
                       "words": ["Bomb", "bomb"], "stats": {"deleted": 5}, "channel_id": CH})
    store.add_channel(CH2)
    store2 = Store(tmp_path / "s.db")
    assert store2.settings["english_mode"] == "delete_all"
    assert store2.settings["flags"]["block_gif"] is False and store2.settings["flags"]["block_links"] is True
    assert store2.admins[9].restricted and store2.signatures["zed"] == 9
    assert store2.words == ["bomb"] and store2.stats["deleted"] == 5 and store2.bound_channel == CH
    assert store2.channels == {CH, CH2}


def test_railway_config(monkeypatch, tmp_path):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "token")
    monkeypatch.setenv("OWNER_ID", "1")
    monkeypatch.setenv("ALLOWED_CHAT_ID", "-100123")
    monkeypatch.setenv("PORT", "8080")
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "bot.up.railway.app")
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(tmp_path))

    cfg = Config.load()

    assert cfg.use_webhook
    assert cfg.webhook_base == "https://bot.up.railway.app"
    assert cfg.db_path == tmp_path / "bot.db"


def test_speed(env):
    """A clean post must be evaluated in well under a millisecond."""
    guard, _ = env
    guard.store.add_words([f"word{i}" for i in range(2000)], 0)
    guard.store.settings["forbidden_words_enabled"] = True
    guard.store.settings["english_mode"] = "delete_all"
    from bot.engine import Actor

    m = msg(text="هذا منشور عادي طويل نوعا ما " * 40)
    actor = Actor("anonymous")
    n = 2000
    t0 = time.perf_counter()
    for _ in range(n):
        evaluate(m, actor, guard.store, None)
    per = (time.perf_counter() - t0) / n * 1e6
    print(f"\n{per:.1f} µs per post")
    assert per < 1000
