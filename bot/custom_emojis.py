from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.exceptions import TelegramAPIError
from aiogram.types import TelegramObject

log = logging.getLogger(__name__)


async def load_custom_emoji_map(bot: Bot, set_name: str) -> dict[str, str]:
    try:
        sticker_set = await bot.get_sticker_set(set_name)
    except TelegramAPIError as exc:
        log.warning("Custom emoji set %s unavailable: %s", set_name, exc)
        return {}

    mapping: dict[str, str] = {}
    for sticker in sticker_set.stickers:
        emoji = getattr(sticker, "emoji", None)
        custom_id = getattr(sticker, "custom_emoji_id", None)
        if emoji and custom_id:
            mapping[emoji] = custom_id
    log.info("Loaded %d custom emojis from %s", len(mapping), set_name)
    return mapping


def replace_with_custom_emojis(text: str, mapping: dict[str, str]) -> str:
    for emoji, custom_id in sorted(mapping.items(), key=lambda item: len(item[0]), reverse=True):
        text = text.replace(emoji, f'<tg-emoji emoji-id="{custom_id}">{emoji}</tg-emoji>')
    return text


def replace_button_custom_emojis(markup, mapping: dict[str, str]) -> None:
    buttons = getattr(markup, "inline_keyboard", None)
    if not buttons:
        return
    emojis = sorted(mapping.items(), key=lambda item: len(item[0]), reverse=True)
    for row in buttons:
        for button in row:
            for emoji, custom_id in emojis:
                length = _emoji_prefix_length(button.text, emoji)
                if length is not None:
                    button.text = button.text[length:].lstrip()
                    button.icon_custom_emoji_id = custom_id
                    break


def _emoji_prefix_length(text: str, emoji: str) -> int | None:
    i = j = 0
    variation_selectors = {"\ufe0e", "\ufe0f"}
    while j < len(emoji):
        if emoji[j] in variation_selectors:
            j += 1
        elif i < len(text) and text[i] == emoji[j]:
            i += 1
            j += 1
        else:
            return None
    while i < len(text) and text[i] in variation_selectors:
        i += 1
    return i


class CustomEmojiMiddleware(BaseRequestMiddleware):
    def __init__(self, mapping: dict[str, str]):
        self.mapping = mapping

    async def __call__(self, make_request, bot: Bot, method: TelegramObject):
        if self.mapping:
            for field in ("text", "caption"):
                value = getattr(method, field, None)
                if isinstance(value, str):
                    setattr(method, field, replace_with_custom_emojis(value, self.mapping))
            replace_button_custom_emojis(getattr(method, "reply_markup", None), self.mapping)
        return await make_request(bot, method)
