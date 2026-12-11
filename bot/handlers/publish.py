"""Safe publishing: post to the channel THROUGH the bot.

The bot never receives its own channel posts as updates, so what it
publishes is not re-checked: owners can post anything (links included).
Admins' posts go to the owners for approval first. With this in place the
owner can remove the "Post messages" right from every admin, and a hacked
admin account can no longer publish anything at all.
"""
from __future__ import annotations

import html
import itertools
import time

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from ..engine import Actor, evaluate
from ..guard import Guard
from ..i18n import t
from ..icons import ic

router = Router(name="publish")
router.message.filter(F.chat.type == "private")
_ids = itertools.count(1)
PENDING_TTL = 48 * 3600
MAX_PENDING_PER_ADMIN = 5


def _prune(guard: Guard) -> None:
    now = time.time()
    for k in [k for k, v in guard.pending.items() if now - v["ts"] > PENDING_TTL]:
        del guard.pending[k]


def _pick_kb(guard: Guard, pid: int, lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for c in guard.channel_ids:
        b.row(ic.button(guard._titles.get(c, str(c)), f"pubc:{pid}:{c}", "channels"))
    return b.as_markup()


@router.message(Command("post"))
async def post_cmd(m: Message, guard: Guard) -> None:
    uid = m.from_user.id
    lang = guard.lang(uid)
    if not guard.is_staff(uid):
        return
    src = m.reply_to_message
    if src is None or not guard.channel_ids:
        await m.answer(f"{ic('info')} {t(lang, 'pub.usage')}")
        return
    _prune(guard)
    if not guard.is_owner(uid) and sum(1 for v in guard.pending.values() if v["from"] == uid) >= MAX_PENDING_PER_ADMIN:
        await m.answer(f"{ic('warn')} {t(lang, 'pub.too_many')}")
        return
    pid = next(_ids)
    guard.pending[pid] = {"from": uid, "chat": m.chat.id, "msg": src.message_id, "target": None, "ts": time.time(),
                          "name": m.from_user.full_name, "verdict": None}
    v = evaluate(src, Actor("anonymous"), guard.store, None)
    guard.pending[pid]["verdict"] = v.label(lang) if v else None
    if len(guard.channel_ids) == 1:
        await _route(m, guard, pid, guard.channel_ids[0], lang)
    else:
        for c in guard.channel_ids:
            await guard.title(c)
        await m.answer(f"{ic('channels')} {t(lang, 'pub.pick')}", reply_markup=_pick_kb(guard, pid, lang))


async def _route(m: Message, guard: Guard, pid: int, target: int, lang: str) -> None:
    item = guard.pending.get(pid)
    if item is None:
        await m.answer(t(lang, "pub.gone"))
        return
    item["target"] = target
    title = html.escape(await guard.title(target))
    if guard.is_owner(item["from"]):
        guard.pending.pop(pid, None)
        await _publish(m, guard, item, title, lang)
        return
    # Admin: ask the owners.
    hint = t(lang, "pub.hint", v=html.escape(item["verdict"])) if item["verdict"] else ""
    for owner in guard.owner_ids:
        olang = guard.lang(owner)
        try:
            await guard.bot.copy_message(owner, item["chat"], item["msg"])
            b = InlineKeyboardBuilder()
            b.row(ic.button(t(olang, "pub.approve"), f"pub:ok:{pid}", "ok"),
                  ic.button(t(olang, "pub.reject"), f"pub:no:{pid}", "fail"))
            await guard.bot.send_message(owner, f"{ic('extras')} " + t(
                olang, "pub.review", who=html.escape(item["name"]), id=item["from"], c=title, hint=hint),
                reply_markup=b.as_markup())
        except TelegramAPIError:
            continue
    guard.store.audit(item["from"], "post_submitted", target, None, str(pid))
    await m.answer(f"{ic('ok')} {t(lang, 'pub.sent')}")


async def _publish(m: Message, guard: Guard, item: dict, title: str, lang: str) -> bool:
    try:
        await guard.bot.copy_message(item["target"], item["chat"], item["msg"])
    except TelegramAPIError as e:
        await m.answer(f"{ic('fail')} {t(lang, 'pub.failed', r=html.escape(e.message))}")
        return False
    guard.store.audit(item["from"], "post_published", item["target"], True)
    await m.answer(f"{ic('ok')} {t(lang, 'pub.done', c=title)}")
    return True


async def on_publish_callback(cq: CallbackQuery, guard: Guard, data: str, lang: str) -> None:
    uid = cq.from_user.id
    parts = data.split(":")
    try:
        if parts[0] == "pubc":
            pid, target = int(parts[1]), int(parts[2])
            item = guard.pending.get(pid)
            if item is None or item["from"] != uid or not guard.is_protected_channel(target):
                await cq.answer(t(lang, "pub.gone"), show_alert=True)
                return
            await cq.answer()
            await cq.message.delete()
            await _route(cq.message, guard, pid, target, lang)
            return
        action, pid = parts[1], int(parts[2])
    except (IndexError, ValueError):
        await cq.answer()
        return
    if not guard.is_owner(uid):
        await cq.answer(t(lang, "deny.owner"), show_alert=True)
        return
    item = guard.pending.pop(pid, None)
    if item is None:
        await cq.answer(t(lang, "pub.gone"), show_alert=True)
        return
    await cq.answer()
    if action == "ok":
        title = html.escape(await guard.title(item["target"]))
        if await _publish(cq.message, guard, item, title, lang):
            await cq.message.edit_text(f"{ic('ok')} {t(lang, 'pub.approved')}")
            await guard._send(item["from"], f"{ic('ok')} {t(guard.lang(item['from']), 'pub.your_approved')}")
    else:
        guard.store.audit(uid, "post_rejected", item["target"], False, str(pid))
        await cq.message.edit_text(f"{ic('fail')} {t(lang, 'pub.rejected')}")
        await guard._send(item["from"], f"{ic('fail')} {t(guard.lang(item['from']), 'pub.your_rejected')}")
