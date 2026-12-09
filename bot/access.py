from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware, Dispatcher
from aiogram.types import CallbackQuery, Message, TelegramObject

from .guard import Guard


class _PrivateAccessMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        chat = getattr(event, "chat", None)
        if chat is not None and getattr(chat, "type", None) != "private":
            return await handler(event, data)

        guard: Guard = data["guard"]
        user = getattr(event, "from_user", None)
        if user is not None and guard.is_staff(user.id):
            return await handler(event, data)

        if isinstance(event, CallbackQuery):
            await event.answer("⛔ هذا البوت خاص بالمالك والمشرفين المختارين.", show_alert=True)
        elif isinstance(event, Message):
            await event.answer("⛔ هذا البوت خاص بالمالك والمشرفين المختارين.")
        return None


def install_private_access(dp: Dispatcher) -> None:
    middleware = _PrivateAccessMiddleware()
    dp.message.middleware(middleware)
    dp.callback_query.middleware(middleware)
