"""Outgoing-request middleware: rate-limit retries and custom-emoji safety."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot
from aiogram.client.session.middlewares.base import BaseRequestMiddleware, NextRequestMiddlewareType
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError, TelegramRetryAfter
from aiogram.methods import AnswerCallbackQuery, TelegramMethod

from .icons import ic, strip_custom

log = logging.getLogger(__name__)


def _strip(method: TelegramMethod) -> None:
    for field in ("text", "caption"):
        value = getattr(method, field, None)
        if isinstance(value, str) and "<tg-emoji" in value:
            setattr(method, field, strip_custom(value))
    markup = getattr(method, "reply_markup", None)
    for row in getattr(markup, "inline_keyboard", None) or []:
        for b in row:
            if b.icon_custom_emoji_id:
                b.icon_custom_emoji_id = None


class SafeRequests(BaseRequestMiddleware):
    """• Custom emoji only reach private chats (Telegram rejects them in
      channels/groups for bots without a Fragment username, and popups never
      render HTML).
    • 429 Too Many Requests: wait the time Telegram asks for and retry, so a
      burst of alerts never makes a deletion fail.
    • A network blip is retried once."""

    async def __call__(self, make_request: NextRequestMiddlewareType, bot: Bot, method: TelegramMethod):
        chat_id = getattr(method, "chat_id", None)
        if isinstance(method, AnswerCallbackQuery) or (isinstance(chat_id, int) and chat_id < 0):
            _strip(method)
        for attempt in range(4):
            try:
                return await make_request(bot, method)
            except TelegramRetryAfter as e:
                if attempt == 3:
                    raise
                wait = min(e.retry_after, 30)
                log.warning("Rate limited on %s, retrying in %ss", type(method).__name__, wait)
                await asyncio.sleep(wait)
            except TelegramNetworkError:
                if attempt >= 1:
                    raise
                await asyncio.sleep(1)
            except TelegramBadRequest as e:
                msg = e.message.lower()
                if attempt == 0 and ("emoji" in msg or "icon_custom" in msg) and ic.rich:
                    log.warning("Telegram rejected custom emoji (%s); falling back to glyphs", e.message)
                    ic.disable()
                    _strip(method)
                    continue
                raise
        raise RuntimeError("unreachable")
