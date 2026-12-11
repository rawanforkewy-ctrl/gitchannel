"""Black-and-white interface icons.

Every icon has a monochrome Unicode glyph (always works, everywhere) and a
standard emoji used to look it up in a custom emoji pack. When the pack is
loaded and the bot's owner has Telegram Premium, private-chat texts and
buttons show the pack's animated emoji; anywhere Telegram does not allow
custom emoji (channel posts, popup alerts) the glyph is used instead.
"""
from __future__ import annotations

import html
import logging
import re

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardButton

log = logging.getLogger(__name__)

# name -> (standard emoji for the pack lookup, monochrome glyph)
ICONS: dict[str, tuple[str, str]] = {
    "shield": ("🛡", "◈"),
    "rules": ("📋", "☰"),
    "text": ("🔗", "⌁"),
    "media": ("🖼", "▣"),
    "quotes": ("💬", "❝"),
    "extras": ("✏️", "✎"),
    "behaviour": ("⏱", "◷"),
    "images": ("📷", "◩"),
    "words": ("🚫", "⊘"),
    "english": ("🔤", "Ａ"),
    "punish": ("⚖️", "⚖︎"),
    "emergency": ("🚨", "⚠︎"),
    "admins": ("👮", "♜"),
    "owners": ("👑", "♚"),
    "channels": ("📢", "▶︎"),
    "alerts": ("🔔", "◔"),
    "advanced": ("⚙️", "⚙︎"),
    "stats": ("📊", "▤"),
    "logs": ("📜", "≡"),
    "backup": ("💾", "⇩"),
    "lang": ("🌐", "◐"),
    "back": ("⬅️", "‹"),
    "close": ("✖️", "✕"),
    "on": ("✅", "●"),
    "off": ("⬜", "○"),
    "radio_on": ("🔘", "◉"),
    "radio_off": ("⚪", "○"),
    "ok": ("✔️", "✓"),
    "fail": ("❌", "✕"),
    "add": ("➕", "+"),
    "remove": ("➖", "−"),
    "search": ("🔎", "⌕"),
    "export": ("📤", "⇪"),
    "import": ("📥", "⇓"),
    "frozen": ("🧊", "❄︎"),
    "user": ("👤", "◦"),
    "lock": ("🔒", "⊗"),
    "warn": ("⚠️", "⚠︎"),
    "clock": ("🕒", "◴"),
    "star": ("⭐", "✦"),
    "link": ("🔗", "⌁"),
    "info": ("ℹ️", "ⓘ"),
    "nsfw": ("🔞", "⑱"),
    "eye": ("👁", "◎"),
    "perf": ("⚡", "ϟ"),
    "restore": ("♻️", "↺"),
    "refresh": ("🔄", "⟳"),
}

_TG_EMOJI = re.compile(r'<tg-emoji emoji-id="\d+">(.*?)</tg-emoji>')


class IconSet:
    def __init__(self) -> None:
        self._ids: dict[str, str] = {}  # standard emoji -> custom_emoji_id
        self.pack = ""

    @property
    def rich(self) -> bool:
        return bool(self._ids)

    async def load(self, bot: Bot, pack: str) -> int:
        self._ids, self.pack = {}, ""
        if not pack:
            return 0
        wanted = {std.replace("\ufe0f", "") for std, _ in ICONS.values()}
        try:
            sticker_set = await bot.get_sticker_set(pack)
            for st in sticker_set.stickers:
                emoji = (st.emoji or "").replace("\ufe0f", "")
                if st.custom_emoji_id and emoji in wanted:
                    self._ids.setdefault(emoji, st.custom_emoji_id)
        except (TelegramAPIError, AttributeError, TypeError) as e:
            log.warning("Custom emoji pack %r unavailable: %s", pack, e)
            self._ids = {}
            return 0
        self.pack = pack
        log.info("Custom emoji pack %s: %d/%d icons matched", pack, len(self._ids), len(ICONS))
        return len(self._ids)

    def disable(self) -> None:
        self._ids = {}

    def _id(self, name: str) -> str | None:
        std = ICONS.get(name, ("", ""))[0].replace("️", "")
        return self._ids.get(std)

    def __call__(self, name: str, rich: bool = True) -> str:
        """Icon for message text (HTML). rich=False for places where custom
        emoji are not allowed (channel posts, group alert chats)."""
        std, mono = ICONS.get(name, ("", "•"))
        cid = self._id(name) if rich else None
        if cid:
            return f'<tg-emoji emoji-id="{cid}">{html.escape(std)}</tg-emoji>'
        return mono

    def plain(self, name: str) -> str:
        return ICONS.get(name, ("", "•"))[1]

    def button(self, text: str, data: str, icon: str | None = None) -> InlineKeyboardButton:
        if icon:
            cid = self._id(icon)
            if cid:
                return InlineKeyboardButton(text=text, callback_data=data, icon_custom_emoji_id=cid)
            text = f"{self.plain(icon)} {text}"
        return InlineKeyboardButton(text=text, callback_data=data)


def strip_custom(text: str) -> str:
    return _TG_EMOJI.sub(lambda m: m.group(1), text)


ic = IconSet()
