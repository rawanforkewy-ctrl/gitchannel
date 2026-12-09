"""Enforcement: roles, identity resolution, deleting, admin punishment,
emergency mode, alerts and health monitoring.

Deletion happens first and is awaited; everything else (logging, rights
changes, alerts) runs in background tasks so an offending post disappears as
fast as Telegram allows.
"""
from __future__ import annotations

import asyncio
import html
import logging
import string
import time
from collections import defaultdict

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message

from . import detectors as d
from .config import Config
from .constants import NO_RIGHTS, REQUIRED_BOT_RIGHTS
from .engine import Actor, Verdict
from .i18n import t
from .icons import ic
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
        self._titles: dict[int, str] = {}
        self._tasks: set[asyncio.Task] = set()
        self._emergency_lock = asyncio.Lock()
        self._digest: dict[int, list[str]] = defaultdict(list)
        self._digest_task: asyncio.Task | None = None

    # ------------------------------------------------------------------ roles
    @property
    def channel_id(self) -> int | None:
        return min(self.channel_ids) if self.channel_ids else None

    @property
    def channel_ids(self) -> tuple[int, ...]:
        return tuple(sorted(self.store.channels))

    def is_protected_channel(self, chat_id: int) -> bool:
        return chat_id in self.store.channels

    def is_primary(self, user_id: int | None) -> bool:
        """Owners from the OWNER_ID environment variable: cannot be removed."""
        return user_id is not None and user_id in self.cfg.owner_ids

    def is_owner(self, user_id: int | None) -> bool:
        """Primary owner or an owner added by a primary owner: full control
        except managing owners."""
        return self.is_primary(user_id) or (user_id is not None and user_id in self.store.co_owners)

    @property
    def owner_ids(self) -> set[int]:
        return set(self.cfg.owner_ids) | set(self.store.co_owners)

    def is_staff(self, user_id: int) -> bool:
        """Owner, or an admin who is not currently frozen (read-only access)."""
        if self.is_owner(user_id):
            return True
        a = self.store.admins.get(user_id)
        return a is not None and not a.restricted

    def lang(self, user_id: int | None) -> str:
        return self.store.lang(user_id)

    # ------------------------------------------------------------ background
    def spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._done)

    def _done(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception():
            log.error("Background task failed", exc_info=task.exception())

    async def drain(self) -> None:
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)
        if self._digest_task and not self._digest_task.done():
            self._digest_task.cancel()
        await self._flush_digest()

    # --------------------------------------------------------------- identity
    async def _channel_admins(self, chat_id: int) -> list | None:
        ts, admins = self._admin_cache.get(chat_id, (0.0, None))
        if admins is not None and time.monotonic() - ts < 300:
            return admins
        try:
            admins = await self.bot.get_chat_administrators(chat_id)
        except TelegramAPIError as e:
            log.debug("get_chat_administrators failed: %s", e)
            admins = None
        self._admin_cache[chat_id] = (time.monotonic(), admins)
        return admins

    def invalidate_admin_cache(self) -> None:
        self._admin_cache.clear()

    async def resolve(self, m: Message) -> Actor:
        """Map a post's signature to a registered admin.

        A signature is only the author's display name, which any admin can
        change. So: owners are never identified this way; a name shared by
        two admins (or matching an admin other than the mapped one) is treated
        as an impersonation attempt; and `verified` is only True when the live
        admin list confirms exactly one admin carries this name."""
        sig = m.author_signature
        if not sig:
            return Actor("anonymous")
        key = d.normalize(sig).strip()
        mapped = self.store.signatures.get(key)
        if self.is_owner(mapped):
            return Actor("unknown_signed", None, sig)

        holders: set[int] = set()
        live = await self._channel_admins(m.chat.id)
        for member in live or []:
            u = member.user
            names = (u.full_name, u.first_name, getattr(member, "custom_title", None))
            if any(n and d.normalize(n).strip() == key for n in names):
                holders.add(u.id)
        if len(holders) > 1 or (mapped is not None and holders and holders != {mapped}):
            return Actor("unknown_signed", None, sig, spoof=True)

        uid = mapped
        if uid is None and len(holders) == 1:
            only = next(iter(holders))
            if only in self.store.admins and not self.is_owner(only):
                uid = only
        if uid is None or uid not in self.store.admins:
            return Actor("unknown_signed", None, sig)
        a = self.store.admins[uid]
        verified = live is not None and holders == {uid}
        return Actor("admin" if not a.restricted else "restricted_admin", uid, a.name or sig, verified=verified)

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

    async def watch_rights(self) -> None:
        """Tell owners when the bot loses a required right in a channel."""
        for chat_id in self.channel_ids:
            before = self._bot_rights.get(chat_id, (0.0, {}))[1]
            now = await self.bot_rights(chat_id, force=True)
            lost = [r for r, ok in now.items() if not ok and before.get(r, True)]
            if lost:
                title = await self.title(chat_id)
                await self.notify_owners(lambda lg, title=title, lost=lost: ic("warn") + " " + t(
                    lg, "channel.lost", t=html.escape(title), r=", ".join(lost)))

    async def title(self, chat_id: int) -> str:
        if chat_id not in self._titles:
            try:
                chat = await self.bot.get_chat(chat_id)
            except TelegramAPIError:
                return str(chat_id)
            self._titles[chat_id] = getattr(chat, "title", None) or str(chat_id)
        return self._titles[chat_id]

    async def apply_rights(self, user_id: int, rights: dict) -> tuple[bool, str]:
        channel_ids = self.channel_ids
        if not channel_ids:
            return False, "No protected channels are registered."
        results = await asyncio.gather(*(self._apply_rights(c, user_id, rights) for c in channel_ids))
        failures = [f"{c}: {msg}" for c, (ok, msg) in zip(channel_ids, results, strict=True) if not ok]
        return (not failures, "OK" if not failures else " | ".join(failures))

    async def _apply_rights(self, chat_id: int, user_id: int, rights: dict) -> tuple[bool, str]:
        try:
            await self.bot.promote_chat_member(chat_id, user_id, is_anonymous=False, **dict(NO_RIGHTS, **rights))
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
        """ON strips every admin's real rights in every channel (they stay
        listed); OFF restores each admin's own stored rights exactly."""
        async with self._emergency_lock:
            self.store.set("emergency_mode", on)
            self.store.set("emergency_counters", {})
            self.store.audit(actor_id, "emergency_on" if on else "emergency_off", None, None, reason)
            if on:
                self.store.bump("emergencies")
                targets = [a for a in self.store.admins.values() if not a.restricted]
                results = await asyncio.gather(*(self.restrict_admin(a, actor_id, reason) for a in targets))
            else:
                targets = [a for a in self.store.admins.values() if a.restricted]
                results = await asyncio.gather(*(self.unrestrict_admin(a, actor_id, reason) for a in targets))
            return [(a.user_id, ok, resp) for a, (ok, resp) in zip(targets, results, strict=True)]

    # ------------------------------------------------------------- enforcement
    async def enforce(self, m: Message, actor: Actor, v: Verdict) -> None:
        chat_id = m.chat.id
        ids = [m.message_id, *v.burst]
        try:
            if len(ids) == 1:
                await self.bot.delete_message(chat_id, ids[0])
            else:
                for i in range(0, len(ids), 100):
                    await self.bot.delete_messages(chat_id, ids[i:i + 100])
            deleted = True
        except TelegramAPIError as e:
            log.warning("Delete failed in %s: %s", chat_id, e)
            deleted = False
        self.spawn(self._after(m, actor, v, deleted))

    async def delete_silently(self, m: Message) -> None:
        """Service messages: delete without alerts or punishment."""
        try:
            await self.bot.delete_message(m.chat.id, m.message_id)
            self.store.bump("service")
        except TelegramAPIError as e:
            log.debug("Service message delete failed: %s", e)

    async def _after(self, m: Message, actor: Actor, v: Verdict, deleted: bool) -> None:
        st, s = self.store, self.store.settings
        chat_id = m.chat.id
        st.bump("deleted")
        if v.stat != "deleted":
            st.bump(v.stat)
        content = m.text or m.caption or f"[{_kind(m)}]"
        acts: list[tuple[str, dict]] = [("act.deleted" if deleted else "act.delete_failed", {})]
        extra: list[str] = []  # raw telegram errors
        headline: tuple[str, dict] | None = None

        # 1) Punish an identified admin.
        if actor.kind == "admin":
            a = st.admins.get(actor.user_id)
            mode = s["punishment_mode"]
            if a and mode == "delete_restrict":
                ok, resp = await self.restrict_admin(a, 0, f"Violation: {v.code}")
                acts.append(("act.stripped", {}))
                extra += [] if ok else [resp]
            elif a and mode == "delete_demote":
                ok, resp = await self.demote_admin(a.user_id, 0, f"Violation: {v.code}")
                acts.append(("act.demoted", {}))
                extra += [] if ok else [resp]

        # 2) Signed post we cannot attribute -> never guess: lock everything down.
        elif actor.kind == "unknown_signed" and not s["emergency_mode"]:
            results = await self.set_emergency(True, 0, f"Unidentified signature '{actor.name}' broke: {v.code}")
            acts.append(("act.em_on", {"n": len(results)}))
            headline = ("alert.spoof" if actor.spoof else "alert.unknown_sig", {"sig": html.escape(actor.name)})

        # 2b) A raid post means a compromised admin account: lock down now.
        if v.critical and not s["emergency_mode"]:
            results = await self.set_emergency(True, 0, f"Raid post ({v.code}) in {chat_id}")
            acts.append(("act.em_on", {"n": len(results)}))
            headline = ("alert.raid", {"c": html.escape(await self.title(chat_id))})

        # 3) Zero tolerance while emergency mode is on: re-sweep admins.
        if s["emergency_mode"]:
            leftovers = [a for a in st.admins.values() if not a.restricted]
            if leftovers:
                await asyncio.gather(*(self.restrict_admin(a, 0, "Emergency sweep") for a in leftovers))
                acts.append(("act.sweep", {"n": len(leftovers)}))

        # 4) Auto-trigger emergency after N violations in ONE channel.
        elif s["emergency_trigger_count"] > 0:
            counters = dict(s["emergency_counters"])
            n = counters[str(chat_id)] = counters.get(str(chat_id), 0) + 1
            st.set("emergency_counters", counters)
            if n >= s["emergency_trigger_count"]:
                results = await self.set_emergency(True, 0, f"Auto-trigger: {n} violations in {chat_id}")
                acts.append(("act.em_on", {"n": len(results)}))
                headline = ("alert.auto_em", {"n": n, "c": html.escape(await self.title(chat_id))})

        author_key = actor.name or None
        st.log_violation(actor.user_id, actor.name or "unsigned", v.label("en"), content,
                         "; ".join(t("en", k, **kw) for k, kw in acts) + (f" | {extra}" if extra else ""), chat_id)
        await self.alert(v, author_key, actor.user_id, acts, extra, content, headline, chat_id)

    # ------------------------------------------------------------------ alerts
    def render_alert(self, lang: str, rich: bool, v: Verdict, author: str | None, user_id: int | None,
                     acts: list, extra: list[str], content: str, channel: str) -> str:
        fields = {
            "violation": v.label(lang), "channel": channel, "name": author or t(lang, "unsigned"),
            "user_id": user_id or "-", "link": f"tg://user?id={user_id}" if user_id else "-",
            "time": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() + self.store.settings["utc_offset"] * 3600)),
            "punishment": " + ".join(t(lang, k, **kw) for k, kw in acts) + (f" ({'; '.join(extra)})" if extra else ""),
            "original": content[:1200], "username": "-",
        }
        safe = defaultdict(str, {k: html.escape(str(val)) for k, val in fields.items()})
        tpl = self.store.settings.get("alert_template") or t(lang, "alert.body")
        try:
            body = _format(tpl, safe)
        except ValueError:
            body = _format(t(lang, "alert.body"), safe)
        return f"{ic('emergency', rich)} <b>{t(lang, 'alert.title')}</b>\n\n{body}"

    async def alert(self, v: Verdict, author: str | None, user_id: int | None, acts: list, extra: list[str],
                    content: str, headline: tuple[str, dict] | None, source_chat_id: int) -> None:
        s = self.store.settings
        channel = await self.title(source_chat_id)
        recipients = self.owner_ids | {a.user_id for a in self.store.admins.values() if not a.restricted}
        if s["alert_chat_id"]:
            recipients.add(s["alert_chat_id"])
        elif s["public_alerts"]:
            recipients.add(source_chat_id)
        if s["alert_mode"] == "critical" and not headline:
            return
        sends = []
        for r in recipients:
            private = r > 0
            lang = self.lang(r) if private else "ar"
            body = self.render_alert(lang, private, v, author, user_id, acts, extra, content, channel)
            if headline:
                key, kw = headline
                body = f"{ic('warn', private)} <b>{t(lang, 'alert.high')}</b>\n{t(lang, key, **kw)}\n\n{body}"
                sends.append(self._send(r, body))  # high priority is never delayed
            elif s["alert_mode"] == "digest":
                self._digest[r].append(body)
            else:
                sends.append(self._send(r, body))
        if self._digest and (self._digest_task is None or self._digest_task.done()):
            self._digest_task = asyncio.create_task(self._digest_later())
        await asyncio.gather(*sends)

    async def _digest_later(self) -> None:
        await asyncio.sleep(self.store.settings["alert_digest_seconds"])
        await self._flush_digest()

    async def _flush_digest(self) -> None:
        pending, self._digest = self._digest, defaultdict(list)
        sends = []
        for r, bodies in pending.items():
            if len(bodies) == 1:
                sends.append(self._send(r, bodies[0]))
                continue
            lang = self.lang(r) if r > 0 else "ar"
            text = t(lang, "alert.digest", n=len(bodies)) + "\n\n" + "\n\n— — —\n\n".join(bodies)
            for chunk in _chunks(text, 4000):
                sends.append(self._send(r, chunk))
        await asyncio.gather(*sends)

    async def _send(self, chat_id: int, text: str) -> None:
        try:
            await self.bot.send_message(chat_id, text[:4096], disable_web_page_preview=True)
        except TelegramAPIError as e:
            log.debug("Alert to %s failed (never started the bot?): %s", chat_id, e)

    async def notify_owners(self, render) -> None:
        """render: str, or callable(lang) -> str."""
        await asyncio.gather(*(self._send(o, render(self.lang(o)) if callable(render) else render)
                               for o in self.owner_ids))


def _format(tpl: str, values: dict) -> str:
    """str.format_map, but HTML-escaping the template's literal text so a
    custom template can never break Telegram's HTML parser."""
    out = []
    for literal, field, _spec, _conv in string.Formatter().parse(tpl):
        out.append(html.escape(literal))
        if field is not None:
            out.append(str(values[field]))
    return "".join(out)


def _chunks(text: str, size: int) -> list[str]:
    """Split on paragraph boundaries so HTML tags are never cut in half."""
    out, cur = [], ""
    for part in text.split("\n\n"):
        if cur and len(cur) + len(part) + 2 > size:
            out.append(cur)
            cur = ""
        cur = f"{cur}\n\n{part}" if cur else part[:size]
    if cur:
        out.append(cur)
    return out


def _kind(m: Message) -> str:
    for attr in ("photo", "video", "animation", "sticker", "voice", "video_note", "audio", "document",
                 "poll", "contact", "location", "game", "story", "paid_media", "checklist", "dice"):
        if getattr(m, attr):
            return attr
    return "message"
