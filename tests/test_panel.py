"""Drive the panel and commands through the real aiogram dispatcher with the
network layer replaced: catches HTML errors, broken buttons and permission
holes."""
import asyncio
import io
import json
import re
import time

import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Update, User

from bot.access import install_private_access
from bot.config import Config
from bot.constants import PROTECTION_FLAGS, RULE_GROUPS
from bot.guard import Guard
from bot.handlers import channel, commands, panel
from bot.storage import Admin, Store

OWNER, CO, ADMIN, STRANGER, CH = 1, 2, 55, 77, -100123
TAGS = {"b", "i", "code", "pre", "a", "u", "s", "tg-emoji"}


def check_html(text: str):
    stack = []
    for m in re.finditer(r"<(/?)([a-zA-Z-]+)[^>]*>|<", text):
        if m.group(0) == "<":
            raise AssertionError(f"raw '<' in: {text[:200]}")
        closing, tag = m.group(1), m.group(2).lower()
        assert tag in TAGS, f"bad tag {tag} in {text[:200]}"
        if closing:
            assert stack and stack.pop() == tag, f"unbalanced in {text[:200]}"
        else:
            stack.append(tag)
    assert not stack, f"unclosed {stack} in {text[:200]}"


class Recorder:
    def __init__(self):
        self.sent: list[tuple[str, dict]] = []
        self.files: dict[str, bytes] = {}

    async def __call__(self, bot, method):
        name = type(method).__name__
        data = method.model_dump(exclude_none=True)
        if name != "AnswerCallbackQuery":
            for key in ("text", "caption"):
                if isinstance(data.get(key), str):
                    check_html(data[key])
        if name == "SendDocument":
            self.files["last"] = method.document.data
        self.sent.append((name, data))
        if name == "GetMe":
            return User(id=999, is_bot=True, first_name="b", username="b")
        if name in ("GetChatAdministrators",):
            return []
        if name == "GetChat":
            from types import SimpleNamespace
            return SimpleNamespace(title="Chan", full_name="Co")
        if name == "GetChatMember":
            from aiogram.types import ChatMemberAdministrator
            return ChatMemberAdministrator(
                user=User(id=method.user_id, is_bot=False, first_name="Ali"), can_be_edited=True,
                is_anonymous=False, can_manage_chat=True, can_delete_messages=True, can_manage_video_chats=True,
                can_restrict_members=True, can_promote_members=True, can_change_info=True, can_invite_users=True,
                can_post_stories=True, can_edit_stories=True, can_delete_stories=True,
                can_send_welcome_messages=False)
        if name in ("SendMessage", "EditMessageText", "SendDocument"):
            from aiogram.types import Message
            return Message.model_validate({"message_id": 1, "date": int(time.time()),
                                           "chat": {"id": data.get("chat_id", OWNER), "type": "private"}})
        return True

    def texts(self):
        return [d.get("text") or d.get("caption") or "" for n, d in self.sent
                if n in ("SendMessage", "EditMessageText", "SendDocument")]

    def popups(self):
        return [d.get("text", "") for n, d in self.sent if n == "AnswerCallbackQuery"]


@pytest.fixture
def env(tmp_path, monkeypatch):
    rec = Recorder()
    monkeypatch.setattr(Bot, "__call__", lambda self, method, request_timeout=None: rec(self, method))

    async def fake_download(self, file, *a, **k):
        return io.BytesIO(rec.files.get("upload") or rec.files["last"])
    monkeypatch.setattr(Bot, "download", fake_download)
    cfg = Config("123456:ABCdefGhIJKlmNoPQRstuVWXyz0123456789", frozenset({OWNER}), CH, tmp_path / "b.db",
                 tmp_path / "x", "INFO", "", "/tg/x", "s", 0)
    bot = Bot(cfg.bot_token, default=DefaultBotProperties(parse_mode="HTML"))
    store = Store(cfg.db_path)
    store.save_admin(Admin(ADMIN, "Ali <script>"))
    store.add_co_owner(CO, "Co", OWNER)
    guard = Guard(bot, store, cfg)
    dp = Dispatcher(storage=MemoryStorage())
    dp["guard"] = guard
    install_private_access(dp)
    for r in (channel.router, panel.router, commands.router):
        r._parent_router = None  # module-level routers: allow re-attaching per test
    dp.include_routers(channel.router, panel.router, commands.router)
    return dp, bot, guard, rec


_n = iter(range(1, 10**6))


def msg(user, text=None, **extra):
    m = {"message_id": next(_n), "date": int(time.time()), "chat": {"id": user, "type": "private"},
         "from": {"id": user, "is_bot": False, "first_name": "U"}}
    if text is not None:
        m["text"] = text
        if text.startswith("/"):
            m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    m.update(extra)
    return Update.model_validate({"update_id": next(_n), "message": m})


def cb(user, data):
    return Update.model_validate({"update_id": next(_n), "callback_query": {
        "id": str(next(_n)), "chat_instance": "c", "data": data,
        "from": {"id": user, "is_bot": False, "first_name": "U"},
        "message": {"message_id": 1, "date": int(time.time()), "chat": {"id": user, "type": "private"}, "text": "x"}}})


def feed(dp, bot, *updates):
    async def go():
        for u in updates:
            await dp.feed_update(bot, u)
    asyncio.run(go())


def test_every_command_renders_both_languages(env):
    dp, bot, guard, rec = env
    cmds = ["/start", "/help", "/panel", "/stats", "/logs", "/check", "/admins", "/channels", f"/rights {ADMIN}",
            "/setright", f"/setright {ADMIN} can_pin_messages on", f"/setsignature {ADMIN} Ali", "/promote 66",
            f"/restrict {ADMIN}", f"/unrestrict {ADMIN}", "/emergency", "/emergency", "/demote 66", "/promote",
            "/test hello k.xx", "/test مرحبا", "/backup", "/cancel"]
    for _ in range(2):
        for c in cmds:
            feed(dp, bot, msg(OWNER, c))
        feed(dp, bot, msg(OWNER, "/lang"))
    assert guard.store.admins[ADMIN].rights["can_pin_messages"] is True
    assert guard.store.signatures["ali"] == ADMIN
    assert 66 not in guard.store.admins
    texts = rec.texts()
    assert any("Control panel" in x for x in texts) and any("لوحة التحكم" in x for x in texts)
    assert any("Would be deleted" in x or "راح ينحذف" in x for x in texts)


def test_stranger_gets_one_refusal_only(env):
    dp, bot, guard, rec = env
    feed(dp, bot, msg(STRANGER, "/panel"), msg(STRANGER, "/panel"), msg(STRANGER, "/start"), cb(STRANGER, "f:block_gif"))
    assert guard.store.settings["flags"]["block_gif"] is True
    assert sum("خاص" in x for x in rec.texts()) == 1


def test_admins_are_read_only(env):
    """The people the bot polices must not be able to switch it off."""
    dp, bot, guard, rec = env
    feed(dp, bot, msg(ADMIN, "/panel"), cb(ADMIN, "f:block_links"), cb(ADMIN, "em:toggle"),
         cb(ADMIN, "in:alert_chat"), cb(ADMIN, f"ab:{ADMIN}"), msg(ADMIN, "/promote 5"), msg(ADMIN, "/test x"))
    assert guard.store.settings["flags"]["block_links"] is True
    assert guard.store.settings["emergency_mode"] is False
    assert not guard.store.admins[ADMIN].protection_exempt
    assert 5 not in guard.store.admins
    feed(dp, bot, msg(ADMIN, "/stats"), msg(ADMIN, "/check"))
    assert any("Statistics" in x or "الإحصائيات" in x for x in rec.texts())


def test_co_owner_powers_and_limits(env):
    dp, bot, guard, rec = env
    feed(dp, bot, cb(CO, "f:block_video"), msg(CO, "/addowner 9"), cb(CO, "in:owner_add"), cb(CO, f"o:del:{CO}"))
    assert guard.store.settings["flags"]["block_video"] is True  # can configure
    assert 9 not in guard.store.co_owners and CO in guard.store.co_owners  # cannot manage owners
    feed(dp, bot, msg(OWNER, "/addowner 9"), msg(OWNER, f"/delowner {CO}"))
    assert 9 in guard.store.co_owners and CO not in guard.store.co_owners
    assert guard.is_owner(9) and not guard.is_primary(9)


def test_all_buttons(env):
    dp, bot, guard, rec = env
    data = ["p:main", "p:rules", "p:img", "p:en", "p:pun", "p:em", "p:words", "p:alerts", "p:adv", "p:admins",
            "p:owners", "p:channels", f"a:{ADMIN}", "lg:s", "lg:v", "al_public", "w:toggle", "set:reset_tpl", "bk",
            "img:block_all", "en:selected_users", "p:en", "pun:delete_demote", "al:instant",
            f"ar:{ADMIN}:can_edit_messages", f"ax:{ADMIN}:frz", f"ax:{ADMIN}:frz", f"ab:{ADMIN}",
            "em:toggle", "em:toggle", "a:notanumber", "ar:x:y", "lang", "p:rules", "lang"]
    data += [f"g:{g}" for g in RULE_GROUPS] + [f"f:{k}" for k in PROTECTION_FLAGS]
    feed(dp, bot, *(cb(OWNER, d) for d in data))
    s = guard.store.settings
    assert s["image_mode"] == "block_all" and s["punishment_mode"] == "delete_demote" and s["alert_mode"] == "instant"
    assert guard.store.admins[ADMIN].rights["can_edit_messages"] is True
    assert guard.store.admins[ADMIN].protection_exempt
    assert s["emergency_mode"] is False and not guard.store.admins[ADMIN].restricted
    feed(dp, bot, cb(OWNER, "ga:media:1"))
    assert all(s["flags"][f] for f in RULE_GROUPS["media"])
    feed(dp, bot, cb(OWNER, "ga:media:0"))
    assert not any(s["flags"][f] for f in RULE_GROUPS["media"])


def test_text_inputs(env):
    dp, bot, guard, rec = env
    steps = [
        ("in:words_add", "bomb, gun\nسلاح"), ("in:words_remove", "gun"), ("in:words_search", "bo"),
        ("in:flood", "4:6,9:12"), ("in:duplicate", "3:30"), ("in:emergency_trigger_count", "5"),
        ("in:mention_threshold", "6"), ("in:alert_chat", "-100999"), ("in:alert_template", "X {violation} <y>"),
        ("in:english_users", "11, 12"), (f"in:sig:{ADMIN}", "Ali K"), ("in:max_length", "500"),
        ("in:link_whitelist", "https://youtube.com/, t.me/mychannel"), ("in:quiet_hours", "23-7"),
        ("in:utc_offset", "+3"), ("in:alert_digest_seconds", "10"), ("in:flood", "garbage"),
        ("in:quiet_hours", "5-5"), ("in:alert_chat", "12345"),
    ]
    for data, text in steps:
        feed(dp, bot, cb(OWNER, data), msg(OWNER, text))
    s = guard.store.settings
    assert guard.store.words == ["bomb", "سلاح"]
    assert s["flood_thresholds"] == [[4, 6], [9, 12]] and s["duplicate_window"] == 30
    assert s["emergency_trigger_count"] == 5 and s["mention_threshold"] == 6 and s["alert_chat_id"] == -100999
    assert s["english_users"] == [11, 12] and guard.store.signatures["ali k"] == ADMIN
    assert s["max_length"] == 500 and s["link_whitelist"] == ["youtube.com", "t.me/mychannel"]
    assert s["quiet_hours"] == [23, 7] and s["utc_offset"] == 3 and s["alert_digest_seconds"] == 10
    assert sum("غير صالحة" in x for x in rec.texts()) == 3
    feed(dp, bot, cb(OWNER, "w:export"))
    assert any(n == "SendDocument" for n, _ in rec.sent)
    feed(dp, bot, cb(OWNER, "in:words_add"), msg(OWNER, "/stats"))  # a command abandons the prompt
    assert guard.store.words == ["bomb", "سلاح"]


def test_backup_roundtrip(env, tmp_path):
    dp, bot, guard, rec = env
    guard.store.add_words(["alpha", "beta"], OWNER)
    guard.store.settings["flags"]["block_story"] = True
    feed(dp, bot, msg(OWNER, "/backup"))
    backup = json.loads(rec.files["last"])
    assert backup["words"] == ["alpha", "beta"] and backup["co_owners"][0]["user_id"] == CO
    # Restore into a fresh store
    guard.store.remove_words(["alpha", "beta"])
    guard.store.settings["flags"]["block_story"] = False
    doc = {"file_id": "f", "file_unique_id": "u", "file_size": 100, "file_name": "b.json"}
    feed(dp, bot, msg(OWNER, "/restore", document=doc))
    assert guard.store.words == ["alpha", "beta"] and guard.store.settings["flags"]["block_story"] is True
    # Garbage is refused
    rec.files["upload"] = b"not json"
    feed(dp, bot, msg(OWNER, "/restore", document=doc))
    assert "غير صالحة" in rec.texts()[-1] or "صالحة" in rec.texts()[-1]


def test_non_primary_restore_cannot_add_owners(env):
    dp, bot, guard, rec = env
    data = guard.store.export_backup()
    data["co_owners"] = [{"user_id": 4242, "name": "evil"}]
    rec.files["upload"] = json.dumps(data).encode()
    doc = {"file_id": "f", "file_unique_id": "u", "file_size": 100, "file_name": "b.json"}
    feed(dp, bot, msg(CO, "/restore", document=doc))
    assert 4242 not in guard.store.co_owners
