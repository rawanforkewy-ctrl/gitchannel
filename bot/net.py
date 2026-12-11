"""Outgoing-request middleware: rate-limit retries and custom-emoji safety."""
from __future__ import annotations

import asyncio
import heapq
import itertools
import logging
import time

from aiogram import Bot
from aiogram.client.session.middlewares.base import BaseRequestMiddleware, NextRequestMiddlewareType
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError, TelegramRetryAfter
from aiogram.methods import AnswerCallbackQuery, TelegramMethod

from .icons import ic, strip_custom
from .metrics import metrics

log = logging.getLogger(__name__)

# Lower = sooner. During a raid hundreds of alerts and downloads may be
# waiting; a deletion or an admin freeze must never queue behind them.
PRIORITY = {
    "DeleteMessage": 0, "DeleteMessages": 0, "PromoteChatMember": 0, "RestrictChatMember": 0,
    "BanChatMember": 0, "SetChatTitle": 1, "SetChatDescription": 1, "SetChatPhoto": 1, "LeaveChat": 1,
    "GetChatAdministrators": 1, "GetChatMember": 1, "GetChat": 2, "GetMe": 2,
    "AnswerCallbackQuery": 2, "EditMessageText": 3, "EditMessageReplyMarkup": 3, "SendMessage": 3,
    "CopyMessage": 3, "SendDocument": 3, "GetFile": 4,
}
MAX_IN_FLIGHT = 16  # concurrent Telegram requests; the rest wait in priority order


class PriorityGate:
    """A semaphore that hands free slots to the most urgent waiter first.
    Without contention it costs nothing (no queue, no await)."""

    def __init__(self, limit: int = MAX_IN_FLIGHT) -> None:
        self.limit = limit
        self.active = 0
        self._heap: list[tuple[int, int, asyncio.Future]] = []
        self._seq = itertools.count()

    @property
    def waiting(self) -> int:
        return sum(1 for _, _, f in self._heap if not f.done())

    async def acquire(self, priority: int) -> None:
        if self.active < self.limit and not self.waiting:
            self.active += 1
            return
        fut = asyncio.get_running_loop().create_future()
        heapq.heappush(self._heap, (priority, next(self._seq), fut))
        t0 = time.perf_counter()
        try:
            await fut
        except asyncio.CancelledError:
            if fut.done() and not fut.cancelled():  # got the slot just as we were cancelled
                self.release()
            raise
        metrics.add("gate_wait_ms", (time.perf_counter() - t0) * 1000)

    def release(self) -> None:
        while self._heap:
            _, _, fut = heapq.heappop(self._heap)
            if not fut.done():
                fut.set_result(None)  # the slot passes straight to the next waiter
                return
        self.active -= 1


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
    • A network blip is retried once.
    • Priority: deletions and admin freezes go before alerts and downloads."""

    def __init__(self, gate: PriorityGate | None = None) -> None:
        self.gate = gate or PriorityGate()

    async def __call__(self, make_request: NextRequestMiddlewareType, bot: Bot, method: TelegramMethod):
        chat_id = getattr(method, "chat_id", None)
        if isinstance(method, AnswerCallbackQuery) or (isinstance(chat_id, int) and chat_id < 0):
            _strip(method)
        priority = PRIORITY.get(type(method).__name__, 3)
        for attempt in range(4):
            try:
                await self.gate.acquire(priority)
                try:
                    return await make_request(bot, method)
                finally:
                    self.gate.release()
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
