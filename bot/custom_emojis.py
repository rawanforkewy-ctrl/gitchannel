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


class CustomEmojiMiddleware(BaseRequestMiddleware):
    def __init__(self, mapping: dict[str, str]):
        self.mapping = mapping

    async def __call__(self, make_request, bot: Bot, method: TelegramObject):
        if self.mapping:
            for field in ("text", "caption"):
                value = getattr(method, field, None)
                if isinstance(value, str):
                    setattr(method, field, replace_with_custom_emojis(value, self.mapping))
        return await make_request(bot, method)
