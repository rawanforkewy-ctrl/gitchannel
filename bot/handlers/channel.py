"""Channel traffic: the hot path, plus channel membership."""
from __future__ import annotations

import html
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import ChatMemberUpdated, Message

from ..engine import evaluate, evaluate_edit, is_service, media_signature
from ..guard import Guard
from ..i18n import t
from ..icons import ic

log = logging.getLogger(__name__)
router = Router(name="channel")


@router.channel_post()
async def on_post(m: Message, guard: Guard) -> None:
    if not guard.is_protected_channel(m.chat.id):
        return
    if is_service(m):
        if guard.store.settings["flags"]["delete_service"]:
            await guard.delete_silently(m)
        return
    actor = await guard.resolve(m)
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
    verdict = evaluate_edit(m, actor, guard.store) or evaluate(m, actor, guard.store, None)
    if verdict:
        guard.store.recent_posts.pop((m.chat.id, m.message_id), None)
        await guard.enforce(m, actor, verdict)
        return
    guard.store.remember_post(m.chat.id, m.message_id, m.text or m.caption or "", media_signature(m))


async def _leave(bot: Bot, chat_id: int) -> None:
    try:
        await bot.leave_chat(chat_id)
    except TelegramAPIError as e:
        log.info("leave_chat %s failed: %s", chat_id, e)


@router.my_chat_member(F.chat.type.in_({"group", "supergroup", "channel"}))
async def on_membership(ev: ChatMemberUpdated, guard: Guard, bot: Bot) -> None:
    """Channels are protected only when an OWNER adds the bot. Anyone else
    adding it would otherwise share settings, counters and emergency mode
    with the real channels, so the bot leaves and reports it."""
    status = ev.new_chat_member.status
    title = html.escape(ev.chat.title or str(ev.chat.id))
    if ev.chat.type != "channel":
        if status not in ("left", "kicked"):
            log.info("Leaving unsupported chat %s (%s)", ev.chat.id, ev.chat.title)
            await _leave(bot, ev.chat.id)
        return

    if status in ("left", "kicked"):
        if guard.is_protected_channel(ev.chat.id):
            guard.store.remove_channel(ev.chat.id)
            await guard.notify_owners(lambda lg: ic("warn") + " " + t(lg, "channel.removed", t=title))
        return

    adder = ev.from_user.id if ev.from_user else None
    if status == "administrator":
        if guard.is_protected_channel(ev.chat.id):
            guard.store.audit(adder or 0, "bot_rights_changed", ev.chat.id)
            return
        if not guard.is_owner(adder):
            guard.store.audit(adder or 0, "rejected_channel", ev.chat.id, False, ev.chat.title or "")
            await _leave(bot, ev.chat.id)
            await guard.notify_owners(lambda lg: ic("lock") + " " + t(lg, "channel.rejected", u=adder, t=title))
            return
        guard.store.add_channel(ev.chat.id)
        guard.store.audit(adder, "add_channel", ev.chat.id, True, ev.chat.title or "")
        await guard.notify_owners(lambda lg: ic("channels") + " " + t(lg, "channel.added", t=title, id=ev.chat.id))
        return

    # Demoted to a plain member: still listed, but it can no longer enforce.
    if guard.is_protected_channel(ev.chat.id):
        await guard.notify_owners(lambda lg: ic("warn") + " " + t(
            lg, "channel.lost", t=title, r="administrator"))
