"""Drive the panel and commands through the real aiogram dispatcher with the
network layer replaced, to catch HTML/markup errors and broken buttons."""
import asyncio
import time

import pytest
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Update, User

from bot.config import Config
from bot.constants import PROTECTION_FLAGS
from bot.guard import Guard
from bot.handlers import channel, commands, panel
from bot.storage import Admin, Store
from bot.access import install_private_access
from bot.custom_emojis import replace_button_custom_emojis, replace_with_custom_emojis

OWNER, ADMIN, STRANGER, CH = 1, 55, 77, -100123


class Recorder:
    def __init__(self):
        self.sent: list[tuple[str, dict]] = []

    async def __call__(self, bot, method, request_timeout=None):
        name = type(method).__name__
        data = method.model_dump(exclude_none=True)
        # Every outgoing text must be valid Telegram HTML.
        for key in ("text", "caption"):
            if isinstance(data.get(key), str):
                _check_html(data[key])
        self.sent.append((name, data))
        if name == "GetMe":
            return User(id=999, is_bot=True, first_name="b", username="b")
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
        return [d.get("text") or d.get("caption") or "" for n, d in self.sent if n in ("SendMessage", "EditMessageText", "SendDocument")]


def _check_html(text: str):
    """Minimal validator: tags must balance and '<' must start a known tag."""
    import re
    stack = []
    for m in re.finditer(r"<(/?)([a-zA-Z]+)[^>]*>|<", text):
        if m.group(0) == "<":
            raise AssertionError(f"raw '<' in: {text[:200]}")
        closing, tag = m.group(1), m.group(2).lower()
        assert tag in ("b", "i", "code", "pre", "a", "u", "s"), f"bad tag {tag} in {text[:200]}"
        if closing:
            assert stack and stack.pop() == tag, f"unbalanced in {text[:200]}"
        else:
            stack.append(tag)
    assert not stack, f"unclosed {stack} in {text[:200]}"


@pytest.fixture
def env(tmp_path, monkeypatch):
    rec = Recorder()
    monkeypatch.setattr(Bot, "__call__", lambda self, method, request_timeout=None: rec(self, method))
    cfg = Config("123456:ABCdefGhIJKlmNoPQRstuVWXyz0123456789", frozenset({OWNER}), CH, tmp_path / "b.db",
                 tmp_path / "x", "INFO", "", "/tg/x", "s", 0)
    from aiogram.client.default import DefaultBotProperties
    bot = Bot(cfg.bot_token, default=DefaultBotProperties(parse_mode="HTML"))
    store = Store(cfg.db_path)
    store.save_admin(Admin(ADMIN, "Ali <script>"))
    guard = Guard(bot, store, cfg)
    dp = Dispatcher(storage=MemoryStorage())
    dp["guard"] = guard
    install_private_access(dp)
    for r in (channel.router, panel.router, commands.router):
        r._parent_router = None  # module-level routers: allow re-attaching per test
    dp.include_routers(channel.router, panel.router, commands.router)
    return dp, bot, guard, rec


_uid = iter(range(1, 10**6))


def _msg(user, text=None, **extra):
    m = {"message_id": next(_uid), "date": int(time.time()), "chat": {"id": user, "type": "private"},
         "from": {"id": user, "is_bot": False, "first_name": "U"}}
    if text is not None:
        m["text"] = text
        if text.startswith("/"):
            m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    m.update(extra)
    return Update.model_validate({"update_id": next(_uid), "message": m})


def _cb(user, data):
    return Update.model_validate({"update_id": next(_uid), "callback_query": {
        "id": str(next(_uid)), "chat_instance": "c", "data": data,
        "from": {"id": user, "is_bot": False, "first_name": "U"},
        "message": {"message_id": 1, "date": int(time.time()), "chat": {"id": user, "type": "private"}, "text": "x"}}})


def feed(dp, bot, *updates):
    async def go():
        for u in updates:
            await dp.feed_update(bot, u)
    asyncio.run(go())


def test_custom_emojis_use_telegram_entities():
    text = replace_with_custom_emojis("👋 جاهز ✅", {"👋": "123", "✅": "456"})
    assert '<tg-emoji emoji-id="123">👋</tg-emoji>' in text
    assert '<tg-emoji emoji-id="456">✅</tg-emoji>' in text


def test_custom_emojis_use_inline_button_icons():
    button = InlineKeyboardButton(text="🛡️ All protections", callback_data="toggle")
    markup = InlineKeyboardMarkup(inline_keyboard=[[button]])

    replace_button_custom_emojis(markup, {"🛡": "123"})

    assert button.text == "All protections"
    assert button.icon_custom_emoji_id == "123"


def test_every_command_renders(env):
    dp, bot, guard, rec = env
    for cmd in ["/start", "/help", "/panel", "/stats", "/logs", "/check", "/admins", "/rights 55",
                "/setright", "/setright 55 can_pin_messages on", "/setsignature 55 Ali", "/promote 66",
                "/restrict 55", "/unrestrict 55", "/emergency", "/emergency", "/demote 66", "/promote"]:
        feed(dp, bot, _msg(OWNER, cmd))
    assert guard.store.admins[ADMIN].rights["can_pin_messages"] is True
    assert guard.store.signatures["ali"] == ADMIN
    assert 66 not in guard.store.admins
    assert len(rec.texts()) >= 18


def test_stranger_blocked(env):
    dp, bot, guard, rec = env
    initial = guard.store.settings["flags"]["block_gif"]
    feed(dp, bot, _msg(STRANGER, "/start"), _msg(STRANGER, "/panel"), _cb(STRANGER, "f:block_gif"))
    assert guard.store.settings["flags"]["block_gif"] is initial
    assert any("هذا البوت خاص بالمالك والمشرفين المختارين" in t for t in rec.texts())


def test_admin_cannot_manage_admins(env):
    dp, bot, guard, rec = env
    feed(dp, bot, _cb(ADMIN, f"ax:{ADMIN}:dem"), _cb(ADMIN, "in:admin_id"),
         _msg(ADMIN, str(ADMIN)), _msg(ADMIN, "/promote 5"))
    assert ADMIN in guard.store.admins and 5 not in guard.store.admins
    assert not any(n == "SendMessage" and d.get("reply_markup", {}).get("inline_keyboard") for n, d in rec.sent)


def test_all_buttons(env):
    dp, bot, guard, rec = env
    sections = ["p:main", "p:prot", "p:img", "p:en", "p:pun", "p:em", "p:words", "p:set", "p:admins",
                f"a:{ADMIN}", "lg:s", "lg:v", "em:public", "w:toggle", "set:reset_tpl",
                "img:block_all", "en:selected_users", "p:en", "pun:delete_demote",
                f"ar:{ADMIN}:can_edit_messages", f"ax:{ADMIN}:frz", f"ax:{ADMIN}:frz", "em:toggle", "em:toggle"]
    sections += [f"f:{k}" for k in PROTECTION_FLAGS]
    feed(dp, bot, *(_cb(OWNER, d) for d in sections))
    s = guard.store.settings
    assert s["image_mode"] == "block_all" and s["punishment_mode"] == "delete_demote"
    assert s["flags"]["anti_kasra"] is False
    assert guard.store.admins[ADMIN].rights["can_edit_messages"] is True
    assert s["emergency_mode"] is False and not guard.store.admins[ADMIN].restricted


def test_text_inputs(env):
    dp, bot, guard, rec = env
    steps = [
        ("in:words_add", "bomb, gun\nسلاح"), ("in:words_remove", "gun"), ("in:words_search", "bo"),
        ("in:flood", "4:6,9:12"), ("in:duplicate", "3:30"), ("in:emergency_trigger_count", "5"),
        ("in:mention_threshold", "6"), ("in:alert_chat", "-100999"), ("in:alert_template", "X {violation} <y>"),
        ("in:english_users", "11, 12"), (f"in:sig:{ADMIN}", "Ali K"), ("in:flood", "garbage"),
    ]
    for data, text in steps:
        feed(dp, bot, _cb(OWNER, data), _msg(OWNER, text))
    s = guard.store.settings
    assert guard.store.words == ["bomb", "سلاح"]
    assert s["flood_thresholds"] == [[4, 6], [9, 12]] and s["duplicate_window"] == 30
    assert s["emergency_trigger_count"] == 5 and s["mention_threshold"] == 6 and s["alert_chat_id"] == -100999
    assert s["english_users"] == [11, 12] and guard.store.signatures["ali k"] == ADMIN
    assert any("Invalid" in t for t in rec.texts())
    # export after adding words
    feed(dp, bot, _cb(OWNER, "w:export"))
    assert any(n == "SendDocument" for n, _ in rec.sent)
    # a command while a prompt is open runs the command and drops the prompt
    feed(dp, bot, _cb(OWNER, "in:words_add"), _msg(OWNER, "/stats"))
    assert guard.store.words == ["bomb", "سلاح"]
    assert "Statistics" in rec.texts()[-1]


def test_manage_admin_by_id_can_toggle_protection_exemption(env):
    dp, bot, guard, rec = env
    admin = guard.store.admins[ADMIN]
    guard.store.save_admin(admin)

    feed(dp, bot, _cb(OWNER, "p:admins"), _cb(OWNER, "in:admin_id"), _msg(OWNER, str(ADMIN)))
    assert any("Ali &lt;script&gt;" in text for text in rec.texts())
    assert any(
        button.get("callback_data") == f"ab:{ADMIN}:prot" and "All protections: enabled" in button.get("text", "")
        for _, data in rec.sent
        for row in data.get("reply_markup", {}).get("inline_keyboard", [])
        for button in row
    )

    feed(dp, bot, _cb(OWNER, f"ab:{ADMIN}:prot"))
    assert guard.store.admins[ADMIN].protection_exempt

    feed(dp, bot, _cb(OWNER, f"ab:{ADMIN}:prot"))
    assert not guard.store.admins[ADMIN].protection_exempt


def test_custom_template_with_html_is_escaped(env):
    dp, bot, guard, rec = env
    guard.store.settings["alert_template"] = "<b>bad {violation} {nope} {"
    upd = Update.model_validate({"update_id": 1, "channel_post": {
        "message_id": 5, "date": int(time.time()), "chat": {"id": CH, "type": "channel"}, "text": "a <b> k.com"}})
    feed(dp, bot, upd)
    asyncio.run(guard.drain())
    assert any(n == "DeleteMessage" for n, _ in rec.sent)
