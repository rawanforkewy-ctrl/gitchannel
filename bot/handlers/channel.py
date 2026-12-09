"""Channel traffic: the hot path."""
from __future__ import annotations

import html
import logging

from aiogram import Bot, F, Router
from aiogram.types import ChatMemberUpdated, Message

from ..engine import evaluate, evaluate_edit, media_signature
from ..guard import Guard

log = logging.getLogger(__name__)
router = Router(name="channel")


@router.channel_post()
async def on_post(m: Message, guard: Guard) -> None:
    if m.chat.id != guard.channel_id:
        return
    actor = await guard.resolve(m)
    if actor.kind != "owner":
        verdict = evaluate(m, actor, guard.store, guard.rates)
        if verdict:
            await guard.enforce(m, actor, verdict)
            return
    guard.store.remember_post(m.message_id, m.text or m.caption or "", media_signature(m))


@router.edited_channel_post()
async def on_edit(m: Message, guard: Guard) -> None:
    if m.chat.id != guard.channel_id:
        return
    actor = await guard.resolve(m)
    if actor.kind != "owner":
        verdict = evaluate_edit(m, actor, guard.store) or evaluate(m, actor, guard.store, None)
        if verdict:
            guard.store.recent_posts.pop(m.message_id, None)
            await guard.enforce(m, actor, verdict)
            return
    guard.store.remember_post(m.message_id, m.text or m.caption or "", media_signature(m))


@router.my_chat_member(F.chat.type.in_({"group", "supergroup", "channel"}))
async def on_membership(ev: ChatMemberUpdated, guard: Guard, bot: Bot) -> None:
    """Channel-only bot: leave anything that is not the protected channel.
    With no ALLOWED_CHAT_ID set, bind to the first channel we are made admin in."""
    status = ev.new_chat_member.status
    if status in ("left", "kicked"):
        return
    if guard.channel_id is None and ev.chat.type == "channel" and status == "administrator":
        guard.store.bind_channel(ev.chat.id)
        await guard.notify_owners(f"🔗 Now protecting <b>{html.escape(ev.chat.title or '')}</b> (<code>{ev.chat.id}</code>).")
        return
    if ev.chat.id != guard.channel_id:
        log.info("Leaving unauthorized chat %s (%s)", ev.chat.id, ev.chat.title)
        try:
            await bot.leave_chat(ev.chat.id)
        except Exception:  # noqa: BLE001 - best effort
            pass
