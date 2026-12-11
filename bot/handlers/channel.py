"""Channel traffic: the hot path, plus channel membership."""
from __future__ import annotations

import html
import logging
import time

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import ChatMemberUpdated, Message

from .. import scanner, sentinel
from ..content import text_fingerprint
from ..constants import REQUIRED_BOT_RIGHTS
from ..engine import evaluate, evaluate_edit, is_service, media_signature
from ..guard import Guard
from ..i18n import t
from ..icons import ic
from ..metrics import metrics

log = logging.getLogger(__name__)
router = Router(name="channel")


@router.channel_post()
async def on_post(m: Message, guard: Guard) -> None:
    if not guard.is_protected_channel(m.chat.id):
        return
    if is_service(m):
        await sentinel.on_service(guard, m)
        if guard.store.settings["flags"]["delete_service"]:
            await guard.delete_silently(m)
        return
    if guard.album_condemned(m):  # the rest of an album whose other item broke a rule
        await guard.delete_silently(m, stat=None)
        return
    if guard.note_signature(m):
        title = html.escape(await guard.title(m.chat.id))
        guard.spawn(guard.notify_owners(lambda lg: f"{ic('warn')} " + t(lg, "watch.unsigned", c=title)))
    t0 = time.perf_counter()
    metrics.add("lag_s", max(0.0, time.time() - m.date.timestamp()))
    actor = await guard.resolve(m)
    t1 = time.perf_counter()
    verdict = evaluate(m, actor, guard.store, guard.rates)
    metrics.add("eval_us", (time.perf_counter() - t1) * 1e6)
    if verdict:
        await guard.enforce(m, actor, verdict)
        if not verdict.observe:
            metrics.add("react_ms", (time.perf_counter() - t0) * 1000)
            return
    guard.track_album(m)
    guard.store.remember_post(m.chat.id, m.message_id, text_fingerprint(m), media_signature(m))
    flags = guard.store.settings["flags"]
    if flags["archive_posts"]:
        guard.spawn(sentinel.archive_post(guard, m))
    if scanner.has_visual(m):  # porn check (+ OCR) in the background, off the hot path
        guard.spawn(scanner.scan_post(guard, m, actor))


@router.edited_channel_post()
async def on_edit(m: Message, guard: Guard) -> None:
    if not guard.is_protected_channel(m.chat.id):
        return
    actor = await guard.resolve(m)
    verdict = evaluate_edit(m, actor, guard.store)
    if verdict is None:
        probe = m
        old = guard.store.post_record(m.chat.id, m.message_id)
        if old is not None and old == (text_fingerprint(m), media_signature(m)):
            # Only the buttons changed. People cannot add inline buttons from
            # Telegram, only bots can (comments/reactions bots), so ignore them.
            probe = m.model_copy(update={"reply_markup": None})
        verdict = evaluate(probe, actor, guard.store, None)
    if verdict and not verdict.observe:
        guard.store.forget_post(m.chat.id, m.message_id)
        await guard.enforce(m, actor, verdict)
        return
    if verdict:
        await guard.enforce(m, actor, verdict)  # observe mode: report only
    old = guard.store.post_record(m.chat.id, m.message_id)
    new_media = media_signature(m)
    guard.store.remember_post(m.chat.id, m.message_id, text_fingerprint(m), new_media)
    if new_media and (old is None or old[1] != new_media) and scanner.has_visual(m):
        guard.spawn(scanner.scan_post(guard, m, actor))  # the picture itself was swapped: check the new one


@router.chat_member(F.chat.type == "channel")
async def on_member(ev: ChatMemberUpdated, guard: Guard) -> None:
    await sentinel.on_member_update(guard, ev)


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

    adder = ev.from_user.id if ev.from_user else None
    me = await sentinel.bot_id(guard)
    tampered = guard.is_protected_channel(ev.chat.id) and adder not in (None, me) and not guard.is_owner(adder)

    if status in ("left", "kicked"):
        if guard.is_protected_channel(ev.chat.id):
            guard.store.remove_channel(ev.chat.id)
            if tampered:
                await _tampered(guard, ev, "act.bot_removed")
            else:
                await guard.notify_owners(lambda lg: ic("warn") + " " + t(lg, "channel.removed", t=title))
        return

    if status == "administrator":
        if guard.is_protected_channel(ev.chat.id):
            guard.store.audit(adder or 0, "bot_rights_changed", ev.chat.id)
            lost = [r for r in REQUIRED_BOT_RIGHTS if not getattr(ev.new_chat_member, r, True)]
            if tampered and lost:
                await _tampered(guard, ev, "act.bot_limited")
            elif lost:
                await guard.notify_owners(lambda lg: ic("warn") + " " + t(
                    lg, "channel.lost", t=title, r=", ".join(lost)))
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
        if tampered:
            await _tampered(guard, ev, "act.bot_limited")
        else:
            await guard.notify_owners(lambda lg: ic("warn") + " " + t(lg, "channel.lost", t=title, r="administrator"))


async def _tampered(guard: Guard, ev: ChatMemberUpdated, act_key: str) -> None:
    """A non-owner removed or weakened the bot: a takeover in progress."""
    actor = ev.from_user
    res = await sentinel._freeze_actor(guard, ev.chat.id, actor.id, "Tampered with the bot")
    guard.store.bump("admin_alerts")
    if not guard.store.settings["emergency_mode"]:
        await guard.set_emergency(True, 0, f"Bot tampered by {actor.id}")
    title = html.escape(ev.chat.title or str(ev.chat.id))
    await guard.notify_owners(lambda lg: f"{ic('emergency')} <b>{t(lg, 'alert.high')}</b>\n" + t(
        lg, "watch.bot_tampered", c=title, who=html.escape(actor.full_name or str(actor.id)), id=actor.id,
        act=t(lg, act_key), r=html.escape(res)))
