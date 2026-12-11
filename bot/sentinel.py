"""Takeover defences that do not depend on post content.

• Admin watch: Telegram tells the bot WHO added, removed or changed an admin
  and who banned subscribers (chat_member updates carry `from_user`), which
  channel posts never reveal. A non-owner doing that is treated as a
  compromised account: frozen, emergency on, owners alerted.
• Identity lock: the channel's title, photo and description are snapshotted
  and restored the moment they change; username / ownership changes are
  alerted (bots cannot set usernames).
• Name watch: an admin renaming themselves to look like someone else.
• Archive, daily report and optional OCR of images.
"""
from __future__ import annotations

import asyncio
import html
import logging
import shutil
import time
from collections import Counter

from aiogram.exceptions import TelegramAPIError
from aiogram.types import BufferedInputFile, ChatMemberUpdated, Message

from . import detectors as d
from .constants import CRITICAL_SERVICE, NO_RIGHTS
from .engine import Actor, Verdict, evaluate
from .i18n import t
from .icons import ic

log = logging.getLogger(__name__)

ADMIN_STATUSES = ("administrator", "creator")


async def bot_id(guard) -> int:
    if guard._me_id is None:
        guard._me_id = (await guard.bot.me()).id
    return guard._me_id


def _name(user) -> str:
    return html.escape(getattr(user, "full_name", None) or str(getattr(user, "id", "?")))


async def _freeze_actor(guard, chat_id: int, uid: int, reason: str) -> str:
    """Strip a suspect admin. Registered admins are frozen everywhere (their
    saved rights come back on unfreeze); anyone else is demoted in this
    channel if Telegram allows it (only admins the bot promoted)."""
    a = guard.store.admins.get(uid)
    if a is not None:
        ok, resp = await guard.restrict_admin(a, 0, reason)
    else:
        ok, resp = await guard._apply_rights(chat_id, uid, NO_RIGHTS)
        guard.store.audit(0, "freeze_unregistered", uid, ok, f"{reason} | {resp}")
    return "OK" if ok else resp


async def _critical(guard, chat_id: int, key: str, reason: str, **kw) -> None:
    """High-priority alert; emergency on (unless already on)."""
    guard.store.bump("admin_alerts")
    if not guard.store.settings["emergency_mode"]:
        await guard.set_emergency(True, 0, reason)
    title = html.escape(await guard.title(chat_id))
    await guard.notify_owners(lambda lg: f"{ic('emergency')} <b>{t(lg, 'alert.high')}</b>\n" +
                              t(lg, key, c=title, **kw))


# --------------------------------------------------------------- admin watch
async def on_member_update(guard, ev: ChatMemberUpdated) -> None:
    chat_id = ev.chat.id
    if not guard.is_protected_channel(chat_id) or not guard.store.settings["flags"]["watch_admins"]:
        return
    actor, target = ev.from_user, ev.new_chat_member.user
    old, new = ev.old_chat_member.status, ev.new_chat_member.status
    me = await bot_id(guard)
    if actor is None or actor.id == me or target.id == me:
        return  # our own promote/demote/freeze, or about the bot itself (my_chat_member)
    guard.invalidate_admin_cache()
    was_admin, is_admin = old in ADMIN_STATUSES, new in ADMIN_STATUSES
    guard.store.audit(actor.id, f"member:{old}->{new}", target.id, None, f"chat {chat_id}")

    if new == "creator" and old != "creator":
        await _critical(guard, chat_id, "watch.owner_changed", f"Ownership moved to {target.id}",
                        who=_name(target), id=target.id)
        return
    if guard.is_owner(actor.id) or actor.id == target.id:
        return  # the owner manages admins as they like; leaving by oneself is not an attack

    # Mass bans of subscribers by one admin.
    if new in ("kicked", "left") and not was_admin and guard.store.settings["flags"]["watch_mass_bans"]:
        count, window = guard.store.settings["mass_ban_threshold"]
        dq = guard._bans[(chat_id, actor.id)]
        now = time.monotonic()
        dq.append(now)
        while dq and now - dq[0] > window:
            dq.popleft()
        if len(dq) >= count:
            dq.clear()
            res = await _freeze_actor(guard, chat_id, actor.id, "Mass bans")
            await _critical(guard, chat_id, "watch.mass_bans", f"Mass bans by {actor.id}",
                            who=_name(actor), id=actor.id, n=count, s=window, r=html.escape(res))
        return

    if not was_admin and is_admin:
        res = await _freeze_actor(guard, chat_id, actor.id, f"Added admin {target.id} without owner")
        undo = await guard._apply_rights(chat_id, target.id, NO_RIGHTS)
        await _critical(guard, chat_id, "watch.admin_added", f"{actor.id} added admin {target.id}",
                        who=_name(actor), id=actor.id, target=_name(target), tid=target.id,
                        r=html.escape(res), u=html.escape("OK" if undo[0] else undo[1]))
    elif was_admin and not is_admin:
        res = await _freeze_actor(guard, chat_id, actor.id, f"Removed admin {target.id} without owner")
        await _critical(guard, chat_id, "watch.admin_removed", f"{actor.id} removed admin {target.id}",
                        who=_name(actor), id=actor.id, target=_name(target), tid=target.id, r=html.escape(res))
    elif was_admin and is_admin:
        res = await _freeze_actor(guard, chat_id, actor.id, f"Changed rights of {target.id} without owner")
        await _critical(guard, chat_id, "watch.admin_changed", f"{actor.id} changed rights of {target.id}",
                        who=_name(actor), id=actor.id, target=_name(target), tid=target.id, r=html.escape(res))


# ------------------------------------------------------------ identity lock
def _photo_path(guard, chat_id: int):
    folder = guard.data_dir / "identity"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{chat_id}.jpg"


async def snapshot_identity(guard, chat_id: int) -> dict:
    chat = await guard.bot.get_chat(chat_id)
    snap = {"title": getattr(chat, "title", "") or "", "description": getattr(chat, "description", "") or "",
            "username": getattr(chat, "username", "") or "", "photo": False}
    if getattr(chat, "photo", None) is not None:
        try:
            buf = await guard.bot.download(chat.photo.big_file_id)
            _photo_path(guard, chat_id).write_bytes(buf.read())
            snap["photo"] = True
        except (TelegramAPIError, OSError) as e:
            log.warning("Could not save channel photo: %s", e)
    identity = dict(guard.store.settings["identity"])
    identity[str(chat_id)] = snap
    guard.store.set("identity", identity)
    guard._titles[chat_id] = snap["title"] or str(chat_id)
    return snap


async def snapshot_all(guard) -> int:
    n = 0
    for c in guard.channel_ids:
        try:
            await snapshot_identity(guard, c)
            n += 1
        except TelegramAPIError as e:
            log.warning("Snapshot of %s failed: %s", c, e)
    return n


async def on_service(guard, m: Message) -> None:
    """Identity changes and ownership signals arriving as channel service messages."""
    chat_id = m.chat.id
    for attr in CRITICAL_SERVICE:
        if getattr(m, attr, None):
            await _critical(guard, chat_id, f"watch.{attr}", f"Service: {attr}")
            return
    s = guard.store.settings
    snap = s["identity"].get(str(chat_id))
    if not s["flags"]["lock_identity"] or not snap:
        return
    if time.monotonic() < guard._self_change.get(chat_id, 0):
        return  # the service message of our own restore
    what = None
    try:
        if m.new_chat_title is not None and m.new_chat_title != snap["title"]:
            what = "title"
            guard._attempted.setdefault(chat_id, {})["title"] = m.new_chat_title
            guard._self_change[chat_id] = time.monotonic() + 20
            await guard.bot.set_chat_title(chat_id, snap["title"])
        elif (m.new_chat_photo or m.delete_chat_photo) and snap["photo"]:
            what = "photo"
            guard._attempted.setdefault(chat_id, {})["photo"] = m.new_chat_photo[-1].file_id if m.new_chat_photo else ""
            guard._self_change[chat_id] = time.monotonic() + 20
            data = _photo_path(guard, chat_id).read_bytes()
            await guard.bot.set_chat_photo(chat_id, BufferedInputFile(data, "photo.jpg"))
    except (TelegramAPIError, OSError) as e:
        err = html.escape(str(e))
        await guard.notify_owners(lambda lg: f"{ic('warn')} " + t(lg, "identity.failed", w=what, r=err))
        return
    if what:
        await _identity_changed(guard, chat_id, what)


async def _identity_changed(guard, chat_id: int, what: str) -> None:
    guard.store.bump("identity_reverts")
    guard.store.audit(0, f"identity_revert:{what}", chat_id, True)
    if guard.store.settings["flags"]["identity_emergency"]:
        await _critical(guard, chat_id, "identity.reverted", f"Identity changed: {what}", w=what)
    else:
        title = html.escape(await guard.title(chat_id))
        await guard.notify_owners(lambda lg: f"{ic('lock')} " + t(lg, "identity.reverted", c=title, w=what),
                                  button=("identity.keep", f"id:keep:{chat_id}", "backup"))


async def keep_attempted(guard, chat_id: int) -> bool:
    """The owner says the change was theirs: re-apply what was attempted
    (the bot already reverted it) and make it the new saved identity."""
    attempt = guard._attempted.pop(chat_id, None)
    if not attempt:
        return False
    guard._self_change[chat_id] = time.monotonic() + 30
    if "title" in attempt:
        await guard.bot.set_chat_title(chat_id, attempt["title"])
    if "description" in attempt:
        await guard.bot.set_chat_description(chat_id, attempt["description"])
    if "photo" in attempt:
        if attempt["photo"]:
            buf = await guard.bot.download(attempt["photo"])
            await guard.bot.set_chat_photo(chat_id, BufferedInputFile(buf.read(), "photo.jpg"))
        else:
            await guard.bot.delete_chat_photo(chat_id)
    await snapshot_identity(guard, chat_id)
    return True


async def check_identity(guard) -> None:
    """Periodic: description and username have no service message."""
    s = guard.store.settings
    if not s["flags"]["lock_identity"]:
        return
    for c in guard.channel_ids:
        snap = s["identity"].get(str(c))
        if not snap:
            continue
        try:
            chat = await guard.bot.get_chat(c)
        except TelegramAPIError:
            continue
        if (chat.title or "") != snap["title"]:
            guard._self_change[c] = time.monotonic() + 20
            try:
                await guard.bot.set_chat_title(c, snap["title"])
                await _identity_changed(guard, c, "title")
            except TelegramAPIError as e:
                log.warning("Title restore failed: %s", e)
        if (chat.description or "") != snap["description"]:
            guard._attempted.setdefault(c, {})["description"] = chat.description or ""
            try:
                await guard.bot.set_chat_description(c, snap["description"])
                await _identity_changed(guard, c, "description")
            except TelegramAPIError as e:
                log.warning("Description restore failed: %s", e)
        if (chat.username or "") != snap["username"]:
            old, new = snap["username"], chat.username or ""
            await _critical(guard, c, "identity.username", f"Username {old} -> {new}",
                            old=html.escape(old or "-"), new=html.escape(new or "-"))
            identity = dict(s["identity"])
            identity[str(c)] = dict(snap, username=new)  # alert once per change
            guard.store.set("identity", identity)


# -------------------------------------------------------------- name watch
async def watch_names(guard) -> None:
    """An admin renaming themselves (especially to another admin's or an
    owner's name, to borrow their signature) is reported."""
    if not guard.store.settings["flags"]["watch_renames"]:
        return
    for c in guard.channel_ids:
        guard._admin_cache.pop(c, None)
        admins = await guard._channel_admins(c)
        if admins is None:
            continue
        now = {mem.user.id: mem.user.full_name for mem in admins}
        before = guard._names.get(c)
        guard._names[c] = now
        if before is None:
            continue
        counts = Counter(d.normalize(n).strip() for n in now.values())
        for uid, name in now.items():
            old = before.get(uid)
            if old is None or old == name:
                continue
            clash = counts[d.normalize(name).strip()] > 1
            key = "watch.rename_clash" if clash else "watch.rename"
            title = html.escape(await guard.title(c))
            await guard.notify_owners(lambda lg, key=key, uid=uid, old=old, name=name, title=title, clash=clash:
                                      f"{ic('warn' if clash else 'info')} " + t(
                                          lg, key, c=title, id=uid, old=html.escape(old), new=html.escape(name)))


# ------------------------------------------------------------------ archive
async def archive_post(guard, m: Message) -> None:
    target = guard.store.settings["archive_chat_id"]
    if not target or not guard.store.settings["flags"]["archive_posts"]:
        return
    try:
        res = await guard.bot.copy_message(target, m.chat.id, m.message_id)
        guard.store.set_archive_id(m.chat.id, m.message_id, res.message_id)
    except TelegramAPIError as e:
        log.warning("Archive copy failed: %s", e)


async def repost(guard, chat_id: int, n: int) -> int:
    """Re-publish the last `n` archived posts (after a mass deletion)."""
    source = guard.store.settings["archive_chat_id"]
    done = 0
    for archive_id in guard.store.archived(chat_id, n):
        try:
            await guard.bot.copy_message(chat_id, source, archive_id)
            done += 1
            await asyncio.sleep(0.05)
        except TelegramAPIError as e:
            log.warning("Repost failed: %s", e)
    return done


# ---------------------------------------------------------------- OCR
def ocr_available() -> bool:
    try:
        import pytesseract  # noqa: F401
    except ImportError:
        return False
    return shutil.which("tesseract") is not None


async def ocr_check(guard, m: Message, actor: Actor) -> None:
    """Read text inside a photo (raid posts are often images) and run the
    text rules on it. Runs after the post is published, in the background."""
    if not m.photo or not ocr_available():
        return
    try:
        buf = await guard.bot.download(m.photo[-1].file_id)
        text = await asyncio.to_thread(_ocr, buf.read())
    except Exception as e:  # noqa: BLE001 - OCR must never break the bot
        log.warning("OCR failed: %s", e)
        return
    if len(text.strip()) < 4:
        return
    probe = m.model_copy(update={"caption": f"{m.caption or ''}\n{text}", "photo": None, "text": None})
    v = evaluate(probe, actor, guard.store, None)
    if v:
        await guard.enforce(m, actor, Verdict(v.code, v.stat, (), (v.detail + " OCR").strip(), v.critical))


def _ocr(data: bytes) -> str:
    import io

    import pytesseract
    from PIL import Image

    img = Image.open(io.BytesIO(data))
    return pytesseract.image_to_string(img, lang="ara+eng", timeout=15)


# ------------------------------------------------------------- daily report
async def daily_report_if_due(guard) -> None:
    s = guard.store.settings
    if not s["flags"]["daily_report"]:
        return
    local = time.gmtime(time.time() + s["utc_offset"] * 3600)
    today = time.strftime("%Y-%m-%d", local)
    if local.tm_hour != s["daily_report_hour"] or guard.store.meta_get("last_report") == today:
        return
    guard.store.meta_set("last_report", today)
    rows = guard.store.violations_since(time.time() - 86400)
    by_kind = Counter(r[0] for r in rows)
    lines_ar = [f"{ic('stats')} <b>{t('ar', 'report.title')}</b>", t("ar", "report.total", n=len(rows))]
    lines_en = [f"{ic('stats')} <b>{t('en', 'report.title')}</b>", t("en", "report.total", n=len(rows))]
    for kind, n in by_kind.most_common(8):
        lines_ar.append(f"  {ic.plain('remove')} {html.escape(kind)}: {n}")
        lines_en.append(f"  {ic.plain('remove')} {html.escape(kind)}: {n}")
    bad = [c for c in guard.channel_ids if c in guard.unreachable]
    status_ar = t("ar", "report.ok") if not bad and not s["emergency_mode"] else t("ar", "report.attention")
    status_en = t("en", "report.ok") if not bad and not s["emergency_mode"] else t("en", "report.attention")
    lines_ar.append(status_ar)
    lines_en.append(status_en)
    await guard.notify_owners(lambda lg: "\n".join(lines_en if lg == "en" else lines_ar))
