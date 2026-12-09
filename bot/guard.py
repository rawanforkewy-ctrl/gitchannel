"""Enforcement: identity resolution, deleting, admin punishment, emergency
mode and alerts. Deletion happens first and is awaited; everything else
(logging, rights changes, DMs) runs in a background task so the offending
post disappears as fast as Telegram allows.
"""
from __future__ import annotations

import asyncio
import html
import logging
import time
from collections import defaultdict

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message

from . import detectors as d
from .config import Config
from .constants import DEFAULT_ALERT_TEMPLATE, NO_RIGHTS, REQUIRED_BOT_RIGHTS
from .engine import Actor, Verdict
from .storage import Admin, Store

log = logging.getLogger(__name__)


class Guard:
    def __init__(self, bot: Bot, store: Store, cfg: Config):
        self.bot = bot
        self.store = store
        self.cfg = cfg
        if cfg.channel_id is not None and not store.channel_registry_initialized:
            store.bind_channel(cfg.channel_id)
        self.rates = d.RateTracker()
        self._admin_cache: dict[int, tuple[float, list]] = {}
        self._bot_rights: dict[int, tuple[float, dict]] = {}
        self._tasks: set[asyncio.Task] = set()
        self._emergency_lock = asyncio.Lock()

    # ----------------------------------------------------------------- basics
    @property
    def channel_id(self) -> int | None:
        return min(self.channel_ids) if self.channel_ids else None

    @property
    def channel_ids(self) -> tuple[int, ...]:
        return tuple(sorted(self.store.channels))

    def is_protected_channel(self, chat_id: int) -> bool:
        return chat_id in self.store.channels

    def is_owner(self, user_id: int | None) -> bool:
        return user_id is not None and user_id in self.cfg.owner_ids

    def is_staff(self, user_id: int) -> bool:
        """Owner, or an admin who is not currently restricted."""
        if self.is_owner(user_id):
            return True
        a = self.store.admins.get(user_id)
        return a is not None and not a.restricted

    def spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._done)

    def _done(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception():
            log.error("Background task failed", exc_info=task.exception())

    async def drain(self) -> None:
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

    # --------------------------------------------------------------- identity
    async def _channel_admins(self, chat_id: int) -> list:
        ts, admins = self._admin_cache.get(chat_id, (0.0, []))
        if time.monotonic() - ts < 300:
            return admins
        try:
            admins = await self.bot.get_chat_administrators(chat_id)
        except TelegramAPIError as e:
            log.debug("get_chat_administrators failed: %s", e)
        self._admin_cache[chat_id] = (time.monotonic(), admins)
        return admins

    def invalidate_admin_cache(self) -> None:
        self._admin_cache.clear()

    async def resolve(self, m: Message) -> Actor:
        sig = m.author_signature
        if not sig:
            return Actor("anonymous")
        key = d.normalize(sig).strip()
        uid = self.store.signatures.get(key)
        if self.is_owner(uid):
            return Actor("unknown_signed", None, sig)
        if uid is None:
            # Signatures are editable text, so never use them to identify an owner.
            for member in await self._channel_admins(m.chat.id):
                u = member.user
                names = (u.full_name, u.first_name, u.username, getattr(member, "custom_title", None))
                if (not self.is_owner(u.id) and u.id in self.store.admins
                        and any(n and d.normalize(n).strip() == key for n in names)):
                    uid = u.id
                    break
        if uid is None:
            return Actor("unknown_signed", None, sig)
        if self.is_owner(uid):
            return Actor("owner", uid, sig)
        a = self.store.admins.get(uid)
        if a is None:
            return Actor("unknown_signed", None, sig)
        return Actor("admin" if not a.restricted else "restricted_admin", uid, a.name or sig)

    # ------------------------------------------------------- telegram rights
    async def bot_rights(self, chat_id: int, force: bool = False) -> dict[str, bool]:
        ts, rights = self._bot_rights.get(chat_id, (0.0, {}))
        if not force and rights and time.monotonic() - ts < 120:
            return rights
        try:
            me = await self.bot.me()
            member = await self.bot.get_chat_member(chat_id, me.id)
            rights = {r: bool(getattr(member, r, False)) for r in REQUIRED_BOT_RIGHTS}
        except TelegramAPIError as e:
            log.warning("Could not read the bot's own rights in %s: %s", chat_id, e)
            rights = dict.fromkeys(REQUIRED_BOT_RIGHTS, False)
        self._bot_rights[chat_id] = (time.monotonic(), rights)
        return rights

    async def apply_rights(self, user_id: int, rights: dict) -> tuple[bool, str]:
        channel_ids = self.channel_ids
        if not channel_ids:
            return False, "No protected channels are registered."
        results = await asyncio.gather(*(self._apply_rights(chat_id, user_id, rights)
                                         for chat_id in channel_ids))
        failures = [f"{chat_id}: {message}" for chat_id, (ok, message) in zip(channel_ids, results)
                    if not ok]
        return (not failures, "OK" if not failures else " | ".join(failures))

    async def _apply_rights(self, chat_id: int, user_id: int, rights: dict) -> tuple[bool, str]:
        try:
            await self.bot.promote_chat_member(
                chat_id, user_id, is_anonymous=False, **dict(NO_RIGHTS, **rights)
            )
            self.invalidate_admin_cache()
            return True, "OK"
        except TelegramAPIError as e:
            return False, e.message

    async def strip_rights(self, user_id: int) -> tuple[bool, str]:
        return await self.apply_rights(user_id, NO_RIGHTS)

    async def restrict_admin(self, a: Admin, actor_id: int, reason: str) -> tuple[bool, str]:
        a.restricted = True
        self.store.save_admin(a)
        ok, resp = await self.strip_rights(a.user_id)
        self.store.audit(actor_id, "restrict", a.user_id, ok, f"{reason} | telegram: {resp}")
        return ok, resp

    async def unrestrict_admin(self, a: Admin, actor_id: int, reason: str) -> tuple[bool, str]:
        a.restricted = False
        self.store.save_admin(a)
        ok, resp = await self.apply_rights(a.user_id, a.rights)
        self.store.audit(actor_id, "unrestrict", a.user_id, ok, f"{reason} | telegram: {resp}")
        return ok, resp

    async def demote_admin(self, user_id: int, actor_id: int, reason: str) -> tuple[bool, str]:
        ok, resp = await self.strip_rights(user_id)
        self.store.remove_admin(user_id)
        self.store.remove_signatures_of(user_id)
        self.store.audit(actor_id, "demote", user_id, ok, f"{reason} | telegram: {resp}")
        return ok, resp

    # --------------------------------------------------------------- emergency
    async def set_emergency(self, on: bool, actor_id: int, reason: str) -> list[tuple[int, bool, str]]:
        """ON strips every admin's real rights (they stay listed); OFF restores
        each admin's own stored rights exactly. Runs all API calls in parallel."""
        async with self._emergency_lock:
            self.store.set("emergency_mode", on)
            self.store.set("emergency_counter", 0)
            self.store.audit(actor_id, "emergency_on" if on else "emergency_off", None, None, reason)
            if on:
                self.store.bump("emergencies")
                targets = [a for a in self.store.admins.values() if not a.restricted]
                results = await asyncio.gather(*(self.restrict_admin(a, actor_id, reason) for a in targets))
            else:
                targets = [a for a in self.store.admins.values() if a.restricted]
                results = await asyncio.gather(*(self.unrestrict_admin(a, actor_id, reason) for a in targets))
            return [(a.user_id, ok, resp) for a, (ok, resp) in zip(targets, results, strict=False)]

    # ------------------------------------------------------------- enforcement
    async def enforce(self, m: Message, actor: Actor, v: Verdict) -> None:
        chat_id = m.chat.id
        ids = [m.message_id, *v.burst]
        try:
            if len(ids) == 1:
                await self.bot.delete_message(chat_id, ids[0])
            else:
                await self.bot.delete_messages(chat_id, ids[:100])
            deleted = True
        except TelegramAPIError as e:
            log.warning("Delete failed in %s: %s", chat_id, e)
            deleted = False
        self.spawn(self._after(m, actor, v, deleted))

    async def _after(self, m: Message, actor: Actor, v: Verdict, deleted: bool) -> None:
        st, s = self.store, self.store.settings
        st.bump("deleted")
        if v.stat != "deleted":
            st.bump(v.stat)
        content = m.text or m.caption or f"[{_kind(m)}]"
        action = "Deleted" if deleted else "Delete FAILED (bot needs 'Delete messages')"
        notes: list[str] = []
        headline: str | None = None

        # 1) Punish an identified admin.
        if actor.kind == "admin":
            a = st.admins.get(actor.user_id)
            mode = s["punishment_mode"]
            if a and mode == "delete_restrict":
                ok, resp = await self.restrict_admin(a, 0, f"Violation: {v.violation}")
                notes.append("admin rights stripped" if ok else f"could not strip rights ({resp})")
            elif a and mode == "delete_demote":
                ok, resp = await self.demote_admin(a.user_id, 0, f"Violation: {v.violation}")
                notes.append("admin demoted" if ok else f"removed from bot list, Telegram refused ({resp})")

        # 2) Signed post we cannot attribute -> never guess: lock everything down.
        elif actor.kind == "unknown_signed" and not s["emergency_mode"]:
            results = await self.set_emergency(True, 0, f"Unidentified signature '{actor.name}' broke: {v.violation}")
            notes.append(f"EMERGENCY MODE ON, {len(results)} admin(s) frozen")
            headline = (
                f"A post signed <b>{html.escape(actor.name)}</b> broke a rule, and Telegram does not "
                "reveal which account wrote it. The bot did not guess: emergency mode is ON and every "
                "admin is frozen. Map the signature with <code>/setsignature &lt;user_id&gt; "
                f"{html.escape(actor.name)}</code>, then turn emergency off from /panel."
            )

        # 3) Zero tolerance while emergency mode is on: re-sweep admins.
        if s["emergency_mode"]:
            leftovers = [a for a in st.admins.values() if not a.restricted]
            if leftovers:
                await asyncio.gather(*(self.restrict_admin(a, 0, "Emergency sweep") for a in leftovers))
                notes.append(f"emergency sweep froze {len(leftovers)} admin(s)")

        # 4) Auto-trigger emergency after N violations.
        elif s["emergency_trigger_count"] > 0:
            st.set("emergency_counter", s["emergency_counter"] + 1)
            if s["emergency_counter"] >= s["emergency_trigger_count"]:
                n = s["emergency_counter"]
                results = await self.set_emergency(True, 0, f"Auto-trigger: {n} violations")
                notes.append(f"AUTO EMERGENCY after {n} violations, {len(results)} admin(s) frozen")
                headline = f"{n} violations reached the auto-emergency threshold. All admins are frozen."

        if notes:
            action += " + " + "; ".join(notes)
        author = actor.name or ("Owner" if actor.kind == "owner" else "Channel (unsigned)")
        st.log_violation(actor.user_id, author, v.violation, content, action)
        await self.alert(v.violation, author, actor.user_id, action, content, headline, m.chat.id)

    # ------------------------------------------------------------------ alerts
    def _render(self, **fields) -> str:
        tpl = self.store.settings.get("alert_template") or DEFAULT_ALERT_TEMPLATE
        safe = defaultdict(str, {k: html.escape(str(v)) for k, v in fields.items()})
        try:
            return _format(tpl, safe)
        except ValueError:  # malformed braces in a custom template
            return _format(DEFAULT_ALERT_TEMPLATE, safe)

    async def alert(self, violation: str, name: str, user_id: int | None, action: str,
                    content: str, headline: str | None = None, source_chat_id: int | None = None) -> None:
        body = self._render(
            violation=violation, name=name, username="-", user_id=user_id or "not available",
            link=f"tg://user?id={user_id}" if user_id else "-", time=time.strftime("%Y-%m-%d %H:%M:%S"),
            punishment=action, original=content[:1500],
        )
        if headline:
            body = f"‼️ <b>HIGH PRIORITY</b>\n{headline}\n\n{body}"
        recipients = set(self.cfg.owner_ids) | {a.user_id for a in self.store.admins.values() if not a.restricted}
        s = self.store.settings
        if s["alert_chat_id"]:
            recipients.add(s["alert_chat_id"])
        elif s["public_alerts"] and source_chat_id is not None:
            recipients.add(source_chat_id)
        await asyncio.gather(*(self._send(r, body) for r in recipients))

    async def _send(self, chat_id: int, text: str) -> None:
        try:
            await self.bot.send_message(chat_id, text[:4096], disable_web_page_preview=True)
        except TelegramAPIError as e:
            log.debug("Alert to %s failed (never started the bot?): %s", chat_id, e)

    async def notify_owners(self, text: str) -> None:
        await asyncio.gather(*(self._send(o, text) for o in self.cfg.owner_ids))


def _format(tpl: str, values: dict) -> str:
    """str.format_map, but HTML-escaping the template's literal text so a
    user template can never break Telegram's HTML parser."""
    import string

    out = []
    for literal, field, _spec, _conv in string.Formatter().parse(tpl):
        out.append(html.escape(literal))
        if field is not None:
            out.append(str(values[field]))
    return "".join(out)


def _kind(m: Message) -> str:
    for attr in ("photo", "video", "animation", "sticker", "voice", "video_note", "audio", "document",
                 "poll", "contact", "location", "game"):
        if getattr(m, attr):
            return attr
    return "message"
