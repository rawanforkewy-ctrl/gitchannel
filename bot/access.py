"""Private-chat gate: only owners and (non-frozen) admins reach any handler.
Strangers get one short refusal; nothing else is processed for them."""
from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware, Dispatcher
from aiogram.types import CallbackQuery, Message, TelegramObject

from .guard import Guard
from .i18n import t
from .icons import ic


class _PrivateAccessMiddleware(BaseMiddleware):
    def __init__(self) -> None:
        self._last_refusal: dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        chat = getattr(event, "chat", None) or getattr(getattr(event, "message", None), "chat", None)
        if chat is not None and getattr(chat, "type", None) != "private":
            return await handler(event, data)

        guard: Guard = data["guard"]
        user = getattr(event, "from_user", None)
        if user is not None and guard.is_staff(user.id):
            return await handler(event, data)

        # Strangers: refuse, at most once a minute per user (no reply-spam amplification).
        if user is not None:
            now = time.monotonic()
            if now - self._last_refusal.get(user.id, 0) < 60:
                if isinstance(event, CallbackQuery):
                    await event.answer()
                return None
            self._last_refusal[user.id] = now
            if len(self._last_refusal) > 10_000:
                self._last_refusal.clear()
        text = ic.plain("lock") + " " + t("ar", "deny.private") + "\n" + t("en", "deny.private")
        if isinstance(event, CallbackQuery):
            await event.answer(text, show_alert=True)
        elif isinstance(event, Message):
            await event.answer(text)
        return None


def install_private_access(dp: Dispatcher) -> None:
    middleware = _PrivateAccessMiddleware()
    dp.message.middleware(middleware)
    dp.callback_query.middleware(middleware)
