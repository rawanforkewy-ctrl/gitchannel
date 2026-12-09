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
    if not guard.is_protected_channel(m.chat.id):
        return
    actor = await guard.resolve(m)
    if actor.kind != "owner":
        verdict = evaluate(m, actor, guard.store, guard.rates)
        if verdict:
            await guard.enforce(m, actor, verdict)
            return
    guard.store.remember_post(m.chat.id, m.message_id, m.text or m.caption or "", media_signature(m))


@router.edited_channel_post()
async def on_edit(m: Message, guard: Guard) -> None:
    if not guard.is_protected_channel(m.chat.id):
        return
    actor = await guard.resolve(m)
    if actor.kind != "owner":
        verdict = evaluate_edit(m, actor, guard.store) or evaluate(m, actor, guard.store, None)
        if verdict:
            guard.store.recent_posts.pop((m.chat.id, m.message_id), None)
            await guard.enforce(m, actor, verdict)
            return
    guard.store.remember_post(m.chat.id, m.message_id, m.text or m.caption or "", media_signature(m))


@router.my_chat_member(F.chat.type.in_({"group", "supergroup", "channel"}))
async def on_membership(ev: ChatMemberUpdated, guard: Guard, bot: Bot) -> None:
    """Track every channel where the bot is an administrator; leave group chats."""
    status = ev.new_chat_member.status
    if status in ("left", "kicked"):
        if ev.chat.type == "channel":
            guard.store.remove_channel(ev.chat.id)
        return
    if ev.chat.type == "channel":
        if status == "administrator":
            added = guard.store.add_channel(ev.chat.id)
            if added:
                await guard.notify_owners(
                    f"🔗 Now protecting <b>{html.escape(ev.chat.title or '')}</b> "
                    f"(<code>{ev.chat.id}</code>)."
                )
        else:
            log.info("Bot is not an administrator in channel %s (%s)", ev.chat.id, ev.chat.title)
        return
    log.info("Leaving unsupported chat %s (%s)", ev.chat.id, ev.chat.title)
    await bot.leave_chat(ev.chat.id)
