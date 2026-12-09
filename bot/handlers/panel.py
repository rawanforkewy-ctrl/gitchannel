"""Inline control panel (private chat), Arabic/English, black-and-white icons.

Permissions:
  • owners (primary + added): everything in the panel
  • primary owners only: adding/removing owners
  • admins: read-only (stats, logs, language) — the people the bot polices
    must never be able to switch the policing off.
"""
from __future__ import annotations

import html
import json
import time

from aiogram import Bot, F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from ..constants import (ALERT_MODES, ENGLISH_MODES, IMAGE_MODES, PROTECTION_FLAGS, PUNISHMENT_MODES,
                         RULE_GROUPS, TELEGRAM_RIGHTS)
from ..guard import Guard
from ..i18n import t
from ..icons import ic
from ..storage import Admin

router = Router(name="panel")
router.message.filter(F.chat.type == "private")

Btn = tuple  # (text, callback_data, icon | None)
GROUP_ICONS = {"text": "text", "media": "media", "quotes": "quotes", "extras": "extras", "behaviour": "behaviour"}


class Input(StatesGroup):
    value = State()


# ------------------------------------------------------------------ helpers
def _kb(rows: list[list[Btn]], lang: str, back: str | None = "p:main") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for row in rows:
        b.row(*(ic.button(*btn) for btn in row))
    nav = [ic.button(t(lang, "btn.back"), back, "back")] if back else []
    b.row(*nav, ic.button(t(lang, "btn.close"), "x", "close"))
    return b.as_markup()


def _tick(on: bool) -> str:
    return "on" if on else "off"


def _radio(options, current: str, prefix: str, lang: str) -> list[list[Btn]]:
    return [[(t(lang, f"{prefix}.{k}"), f"{prefix}:{k}", "radio_on" if k == current else "radio_off")]
            for k in options]


def _h(icon: str, text: str) -> str:
    return f"{ic(icon)} {text}"


# ----------------------------------------------------------------- sections
def main_view(guard: Guard, lang: str) -> tuple[str, InlineKeyboardMarkup]:
    s = guard.store.settings
    head = [_h("shield", t(lang, "main.title")), "",
            f"{ic('channels')} {t(lang, 'main.channels', n=len(guard.channel_ids))}"]
    if s["emergency_mode"]:
        head.append(f"{ic('emergency')} {t(lang, 'main.emergency_on')}")
    rows = [
        [(t(lang, "btn.rules"), "p:rules", "rules"), (t(lang, "btn.words"), "p:words", "words")],
        [(t(lang, "btn.images"), "p:img", "images"), (t(lang, "btn.english"), "p:en", "english")],
        [(t(lang, "btn.punish"), "p:pun", "punish"), (t(lang, "btn.emergency"), "p:em", "emergency")],
        [(t(lang, "btn.admins"), "p:admins", "admins"), (t(lang, "btn.owners"), "p:owners", "owners")],
        [(t(lang, "btn.channels"), "p:channels", "channels"), (t(lang, "btn.alerts"), "p:alerts", "alerts")],
        [(t(lang, "btn.advanced"), "p:adv", "advanced"), (t(lang, "btn.backup"), "bk", "backup")],
        [(t(lang, "btn.stats"), "lg:s", "stats"), (t(lang, "btn.logs"), "lg:v", "logs")],
        [(t(lang, "btn.lang"), "lang", "lang")],
    ]
    return "\n".join(head), _kb(rows, lang, back=None)


def section(guard: Guard, name: str, lang: str) -> tuple[str, InlineKeyboardMarkup]:
    st, s = guard.store, guard.store.settings
    f = s["flags"]
    if name == "rules":
        rows = []
        for g, flags in RULE_GROUPS.items():
            on = sum(1 for x in flags if f[x])
            rows.append([(f"{t(lang, 'g.' + g)}  ({on}/{len(flags)})", f"g:{g}", GROUP_ICONS[g])])
        return _h("rules", t(lang, "rules.title")), _kb(rows, lang)
    if name.startswith("g:"):
        g = name[2:]
        flags = RULE_GROUPS.get(g, ())
        rows = [[(t(lang, f"f.{x}"), f"f:{x}", _tick(f[x]))] for x in flags]
        rows.append([(t(lang, "btn.all_on"), f"ga:{g}:1", "on"), (t(lang, "btn.all_off"), f"ga:{g}:0", "off")])
        return _h(GROUP_ICONS.get(g, "rules"), t(lang, "group.title", g=t(lang, "g." + g))), _kb(rows, lang, "p:rules")
    if name == "img":
        return _h("images", t(lang, "img.title")), _kb(_radio(IMAGE_MODES, s["image_mode"], "img", lang), lang)
    if name == "en":
        rows = _radio(ENGLISH_MODES, s["english_mode"], "en", lang)
        if s["english_mode"] == "selected_users":
            users = ", ".join(map(str, s["english_users"])) or "-"
            rows.append([(t(lang, "en.allowed", u=users[:40]), "in:english_users", "user")])
        return _h("english", t(lang, "en.title")), _kb(rows, lang)
    if name == "pun":
        return _h("punish", t(lang, "pun.title")), _kb(_radio(PUNISHMENT_MODES, s["punishment_mode"], "pun", lang), lang)
    if name == "em":
        trig = s["emergency_trigger_count"]
        auto = t(lang, "em.auto_val", t=trig) if trig else t(lang, "em.auto_off")
        rows = [
            [(t(lang, "em.on") if s["emergency_mode"] else t(lang, "em.off"), "em:toggle",
              "emergency" if s["emergency_mode"] else "shield")],
            [(t(lang, "em.auto", v=auto), "in:emergency_trigger_count", "clock")],
        ]
        return _h("emergency", t(lang, "em.title")), _kb(rows, lang)
    if name == "words":
        rows = [
            [(t(lang, "words.enabled"), "w:toggle", _tick(s["forbidden_words_enabled"]))],
            [(t(lang, "words.export"), "w:export", "export"), (t(lang, "words.search"), "in:words_search", "search")],
            [(t(lang, "words.add"), "in:words_add", "add"), (t(lang, "words.remove"), "in:words_remove", "remove")],
            [(t(lang, "words.import"), "in:words_import", "import")],
        ]
        return _h("words", t(lang, "words.title", n=len(st.words))), _kb(rows, lang)
    if name == "alerts":
        rows = _radio(ALERT_MODES, s["alert_mode"], "al", lang)
        rows += [
            [(t(lang, "alerts.digest_delay", n=s["alert_digest_seconds"]), "in:alert_digest_seconds", "clock")],
            [(t(lang, "alerts.public"), "al_public", _tick(s["public_alerts"]))],
            [(t(lang, "alerts.chat", v=s["alert_chat_id"] or t(lang, "alerts.private")), "in:alert_chat", "alerts")],
            [(t(lang, "alerts.template"), "in:alert_template", "extras"), (t(lang, "alerts.reset"), "set:reset_tpl", "back")],
        ]
        return _h("alerts", t(lang, "alerts.title") + "\n" + t(lang, "alerts.mode")), _kb(rows, lang)
    if name == "adv":
        q = s["quiet_hours"]
        off = t(lang, "off")
        rows = [
            [(t(lang, "adv.flood", v=_pairs(s["flood_thresholds"]) or off), "in:flood", "behaviour")],
            [(t(lang, "adv.dup", r=s["duplicate_repeat"], w=s["duplicate_window"]), "in:duplicate", "behaviour")],
            [(t(lang, "adv.mentions", n=s["mention_threshold"]), "in:mention_threshold", "user"),
             (t(lang, "adv.hashtags", n=s["hashtag_threshold"]), "in:hashtag_threshold", "text")],
            [(t(lang, "adv.maxlen", v=s["max_length"] or t(lang, "unlimited")), "in:max_length", "text")],
            [(t(lang, "adv.whitelist", n=len(s["link_whitelist"])), "in:link_whitelist", "link")],
            [(t(lang, "adv.quiet", v=f"{q[0]}-{q[1]}" if q else off), "in:quiet_hours", "clock"),
             (t(lang, "adv.tz", v=f"{s['utc_offset']:+g}"), "in:utc_offset", "clock")],
            [(t(lang, "adv.emoji", v=ic.pack or off), "in:emoji_set", "star")],
        ]
        return _h("advanced", t(lang, "adv.title")), _kb(rows, lang)
    if name == "admins":
        return admins_text(guard, lang), admins_kb(guard, lang)
    if name == "owners":
        return owners_text(guard, lang), owners_kb(guard, lang)
    if name == "channels":
        rows = [[(t(lang, "channels.remove", c=c), f"c:del:{c}", "remove")] for c in guard.channel_ids]
        body = t(lang, "channels.title") + "\n\n" + ("\n".join(f"{ic('channels')} <code>{c}</code>"
                                                            for c in guard.channel_ids) or t(lang, "channels.none"))
        return _h("channels", body), _kb(rows, lang)
    return main_view(guard, lang)


def _pairs(pairs: list) -> str:
    return ", ".join(f"{c}/{w}s" for c, w in pairs)


def admins_kb(guard: Guard, lang: str) -> InlineKeyboardMarkup:
    rows = [[(a.name or str(a.user_id), f"a:{a.user_id}", "frozen" if a.restricted else "admins")]
            for a in guard.store.admins.values()]
    rows.append([(t(lang, "admins.promote"), "in:promote", "add"), (t(lang, "admins.by_id"), "in:admin_id", "search")])
    return _kb(rows, lang)


def admin_detail_kb(a: Admin, lang: str) -> InlineKeyboardMarkup:
    rows = [[(t(lang, f"r.{k}"), f"ar:{a.user_id}:{k}", _tick(a.rights.get(k)))] for k in TELEGRAM_RIGHTS]
    rows.append([(t(lang, "admin.exempt_on") if a.protection_exempt else t(lang, "admin.exempt_off"),
                  f"ab:{a.user_id}", "star" if a.protection_exempt else "shield")])
    rows.append([(t(lang, "admin.unfreeze") if a.restricted else t(lang, "admin.freeze"), f"ax:{a.user_id}:frz", "frozen"),
                 (t(lang, "admin.demote"), f"ax:{a.user_id}:dem", "remove")])
    rows.append([(t(lang, "admin.signature"), f"in:sig:{a.user_id}", "extras")])
    return _kb(rows, lang, back="p:admins")


def owners_kb(guard: Guard, lang: str) -> InlineKeyboardMarkup:
    rows = [[(f"{t(lang, 'admin.demote')} {name or uid}", f"o:del:{uid}", "remove")]
            for uid, name in guard.store.co_owners.items()]
    rows.append([(t(lang, "owners.add"), "in:owner_add", "add")])
    return _kb(rows, lang)


# -------------------------------------------------------------------- texts
def admins_text(guard: Guard, lang: str) -> str:
    if not guard.store.admins:
        return _h("admins", t(lang, "admins.title")) + "\n" + t(lang, "admins.none")
    sigs: dict[int, list[str]] = {}
    for sig, uid in guard.store.signatures.items():
        sigs.setdefault(uid, []).append(sig)
    lines = [_h("admins", t(lang, "admins.title"))]
    for a in guard.store.admins.values():
        sig = f" · {html.escape(', '.join(sigs[a.user_id]))}" if a.user_id in sigs else ""
        lines.append(f"{ic('frozen' if a.restricted else 'user')} <code>{a.user_id}</code> {html.escape(a.name)}{sig}")
    return "\n".join(lines)


def admin_detail_text(guard: Guard, a: Admin, lang: str) -> str:
    sigs = [s for s, uid in guard.store.signatures.items() if uid == a.user_id]
    return ic("admins") + " " + t(
        lang, "admin.detail", name=html.escape(a.name or str(a.user_id)), id=a.user_id,
        status=t(lang, "admin.status_frozen" if a.restricted else "admin.status_active"),
        sigs=html.escape(", ".join(sigs)) or "-",
        prot=t(lang, "admin.exempt_on" if a.protection_exempt else "admin.exempt_off"))


def owners_text(guard: Guard, lang: str) -> str:
    lines = [_h("owners", t(lang, "owners.title")), ""]
    lines += [f"{ic('owners')} <code>{o}</code> · {t(lang, 'owners.primary')}" for o in sorted(guard.cfg.owner_ids)]
    lines += [f"{ic('user')} <code>{u}</code> {html.escape(n)}" for u, n in guard.store.co_owners.items()]
    return "\n".join(lines)


def stats_text(guard: Guard, lang: str) -> str:
    st = guard.store.stats
    rows = [("stats.links", "links"), ("stats.words", "words"), ("stats.english", "english"),
            ("stats.media", "media"), ("stats.quotes", "quotes"), ("stats.flood", "flood"),
            ("stats.edits", "edits_blocked"), ("stats.service", "service")]
    lines = [_h("stats", t(lang, "stats.title")),
             f"{t(lang, 'stats.deleted')}: <b>{st.get('deleted', 0)}</b>"]
    lines += [f"  {ic.plain('remove')} {t(lang, k)}: {st.get(key, 0)}" for k, key in rows]
    lines.append(f"{t(lang, 'stats.emergencies')}: {st.get('emergencies', 0)}")
    top = guard.store.top_offender()
    if top:
        lines.append(t(lang, "stats.top", who=html.escape(str(top[0])), n=top[1]))
    per = guard.store.per_channel_counts()
    if per:
        lines.append(t(lang, "stats.per_channel"))
        lines += [f"  {ic.plain('channels')} <code>{c}</code>: {n}" for c, n in per[:10]]
    return "\n".join(lines)


def _when(ts: float, guard: Guard) -> str:
    return time.strftime("%m-%d %H:%M", time.gmtime(ts + guard.store.settings["utc_offset"] * 3600))


def violations_text(guard: Guard, lang: str) -> str:
    rows = guard.store.recent("violations")
    if not rows:
        return _h("logs", t(lang, "logs.none"))
    out = [_h("logs", t(lang, "logs.title"))]
    for row in rows:
        _id, ts, _uid, author, violation, _content, action = row[:7]
        out.append(f"<code>{_when(ts, guard)}</code> {html.escape(author or '?')}: <b>{html.escape(violation)}</b> "
                   f"→ {html.escape(action or '')[:120]}")
    return "\n".join(out)[:4096]


def audit_text(guard: Guard, lang: str) -> str:
    rows = guard.store.recent("audit")
    if not rows:
        return _h("logs", t(lang, "audit.none"))
    out = [_h("logs", t(lang, "audit.title"))]
    for _id, ts, actor, action, target, ok, details in rows:
        mark = "" if ok is None else (" " + ic.plain("ok" if ok else "fail"))
        tgt = f" → <code>{target}</code>" if target else ""
        out.append(f"<code>{_when(ts, guard)}</code> [{actor or 'auto'}] {html.escape(action)}{tgt}{mark} "
                   f"{html.escape(details or '')[:100]}")
    return "\n".join(out)[:4096]


def emergency_report(on: bool, results: list[tuple[int, bool, str]], lang: str) -> str:
    head = ic("emergency" if on else "shield") + " " + t(lang, "em.report_on" if on else "em.report_off")
    if not results:
        return head + " " + t(lang, "em.none")
    lines = [head, t(lang, "em.frozen" if on else "em.restored")]
    for uid, ok, resp in results:
        lines.append(f"{ic.plain('ok' if ok else 'fail')} <code>{uid}</code>" + ("" if ok else f" ({html.escape(resp)})"))
    return "\n".join(lines)


async def set_right(guard: Guard, a: Admin, right: str, value: bool, actor_id: int) -> tuple[bool, str]:
    a.rights[right] = value
    guard.store.save_admin(a)
    if a.restricted:
        guard.store.audit(actor_id, "setright_pending", a.user_id, None, f"{right}={value}")
        return True, "saved, applies when unfrozen"
    ok, resp = await guard.apply_rights(a.user_id, a.rights)
    guard.store.audit(actor_id, "setright", a.user_id, ok, f"{right}={value} | {resp}")
    return ok, resp


async def send_backup(guard: Guard, m: Message, lang: str) -> None:
    data = json.dumps(guard.store.export_backup(), ensure_ascii=False, indent=1).encode()
    name = time.strftime("channel-guard-backup-%Y%m%d-%H%M.json")
    await m.answer_document(BufferedInputFile(data, name), caption=ic("backup") + " " + t(lang, "backup.caption"))


# ---------------------------------------------------------------- callbacks
READ_ONLY = ("lg:", "lang", "x")


async def _show(cq: CallbackQuery, view: tuple[str, InlineKeyboardMarkup]) -> None:
    try:
        await cq.message.edit_text(view[0], reply_markup=view[1])
    except TelegramBadRequest as e:
        if "not modified" not in e.message:
            raise


def _int(text: str) -> int | None:
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


@router.callback_query()
async def on_callback(cq: CallbackQuery, guard: Guard, state: FSMContext, bot: Bot) -> None:
    data, uid = cq.data or "", cq.from_user.id
    lang = guard.lang(uid)
    if not guard.is_owner(uid) and not data.startswith(READ_ONLY):
        await cq.answer(t(lang, "deny.owner"), show_alert=True)
        return
    if (data.startswith("o:del:") or data == "in:owner_add") and not guard.is_primary(uid):
        await cq.answer(t(lang, "deny.primary"), show_alert=True)
        return
    st, s = guard.store, guard.store.settings
    kind, _, arg = data.partition(":")

    if data == "x":
        await cq.message.delete()
    elif data == "lang":
        st.set_lang(uid, "en" if lang == "ar" else "ar")
        lang = guard.lang(uid)
        await cq.answer(t(lang, "lang.set"))
        if guard.is_owner(uid):
            await _show(cq, main_view(guard, lang))
        return
    elif kind == "p":
        await _show(cq, section(guard, arg, lang))
    elif kind == "g":
        await _show(cq, section(guard, data, lang))
    elif kind == "ga":
        g, _, val = arg.partition(":")
        for flag in RULE_GROUPS.get(g, ()):
            s["flags"][flag] = val == "1"
        st.save_settings()
        st.audit(uid, "flags_group", None, None, f"{g}={val}")
        await _show(cq, section(guard, f"g:{g}", lang))
    elif kind == "f" and arg in PROTECTION_FLAGS:
        new = st.toggle_flag(arg)
        st.audit(uid, "flag", None, None, f"{arg}={new}")
        group = next(g for g, flags in RULE_GROUPS.items() if arg in flags)
        await _show(cq, section(guard, f"g:{group}", lang))
    elif kind in ("img", "en", "pun", "al"):
        options, key, sec = {"img": (IMAGE_MODES, "image_mode", "img"), "en": (ENGLISH_MODES, "english_mode", "en"),
                             "pun": (PUNISHMENT_MODES, "punishment_mode", "pun"),
                             "al": (ALERT_MODES, "alert_mode", "alerts")}[kind]
        if arg in options:
            st.set(key, arg)
            st.audit(uid, key, None, None, arg)
        await _show(cq, section(guard, sec, lang))
    elif data == "em:toggle":
        on = not s["emergency_mode"]
        await cq.answer(t(lang, "working"))
        results = await guard.set_emergency(on, uid, "Panel toggle")
        await cq.message.answer(emergency_report(on, results, lang))
        await _show(cq, section(guard, "em", lang))
        return
    elif data == "al_public":
        st.set("public_alerts", not s["public_alerts"])
        await _show(cq, section(guard, "alerts", lang))
    elif data == "w:toggle":
        st.set("forbidden_words_enabled", not s["forbidden_words_enabled"])
        st.audit(uid, "forbidden_words", None, None, str(s["forbidden_words_enabled"]))
        await _show(cq, section(guard, "words", lang))
    elif data == "w:export":
        if not st.words:
            await cq.answer(t(lang, "words.empty"), show_alert=True)
            return
        await cq.message.answer_document(BufferedInputFile("\n".join(st.words).encode(), "forbidden_words.txt"),
                                         caption=f"{ic('words')} {len(st.words)}")
    elif data == "set:reset_tpl":
        st.set("alert_template", "")
        await cq.answer(t(lang, "saved"))
        return
    elif data == "bk":
        await send_backup(guard, cq.message, lang)
    elif kind == "lg":
        if arg == "s":
            await cq.message.answer(stats_text(guard, lang))
        else:
            await cq.message.answer(violations_text(guard, lang))
            await cq.message.answer(audit_text(guard, lang))
    elif kind == "a" and (a := st.admins.get(_int(arg))):
        await _show(cq, (admin_detail_text(guard, a, lang), admin_detail_kb(a, lang)))
    elif kind == "ar":
        a_id, _, right = arg.partition(":")
        a = st.admins.get(_int(a_id))
        if a and right in TELEGRAM_RIGHTS:
            ok, resp = await set_right(guard, a, right, not a.rights.get(right), uid)
            if not ok:
                await cq.answer(t(lang, "refused", r=resp)[:200], show_alert=True)
            await _show(cq, (admin_detail_text(guard, a, lang), admin_detail_kb(a, lang)))
    elif kind == "ab" and (a := st.admins.get(_int(arg))):
        a.protection_exempt = not a.protection_exempt
        st.save_admin(a)
        st.audit(uid, "admin_protection_exemption", a.user_id, None, str(a.protection_exempt))
        await _show(cq, (admin_detail_text(guard, a, lang), admin_detail_kb(a, lang)))
    elif kind == "ax":
        a_id, _, act = arg.partition(":")
        a = st.admins.get(_int(a_id))
        if a and act == "frz":
            fn = guard.unrestrict_admin if a.restricted else guard.restrict_admin
            ok, resp = await fn(a, uid, "Panel")
            if not ok:
                await cq.answer(t(lang, "refused", r=resp)[:200], show_alert=True)
            await _show(cq, (admin_detail_text(guard, a, lang), admin_detail_kb(a, lang)))
        elif a and act == "dem":
            ok, resp = await guard.demote_admin(a.user_id, uid, "Panel")
            if not ok:
                await cq.answer(t(lang, "refused", r=resp)[:200], show_alert=True)
            await _show(cq, section(guard, "admins", lang))
    elif data.startswith("o:del:"):
        target = _int(data[6:])
        if target is not None and st.remove_co_owner(target):
            st.audit(uid, "remove_owner", target, True)
        await _show(cq, section(guard, "owners", lang))
    elif data.startswith("c:del:"):
        chat = _int(data[6:])
        if chat is not None and guard.is_protected_channel(chat):
            st.remove_channel(chat)
            st.audit(uid, "remove_channel", chat, True)
            try:
                await bot.leave_chat(chat)
            except TelegramBadRequest:
                pass
        await _show(cq, section(guard, "channels", lang))
    elif kind == "in":
        await state.set_state(Input.value)
        await state.update_data(field=arg)
        await cq.message.answer(ic("extras") + " " + t(lang, "prompt." + arg.split(":")[0]) + "\n\n" +
                                t(lang, "cancel_hint"))
    await cq.answer()


# -------------------------------------------------------------- text inputs
def _split(text: str) -> list[str]:
    return [w.strip() for line in text.splitlines() for w in line.split(",") if w.strip()]


@router.message(StateFilter(Input.value), Command("cancel"))
async def cancel_input(m: Message, state: FSMContext, guard: Guard) -> None:
    await state.clear()
    await m.answer(t(guard.lang(m.from_user.id), "cancelled"))


def _num(text: str, lo: int, hi: int) -> int | None:
    v = _int(text.strip())
    return v if v is not None and lo <= v <= hi else None


@router.message(StateFilter(Input.value))
async def on_input(m: Message, state: FSMContext, guard: Guard, bot: Bot) -> None:
    data = await state.get_data()
    await state.clear()
    if (m.text or "").startswith("/"):
        raise SkipHandler  # another command: abandon the prompt and run it
    field, uid = data.get("field", ""), m.from_user.id
    lang = guard.lang(uid)
    if not guard.is_owner(uid):
        return
    st, s = guard.store, guard.store.settings
    text = (m.text or m.caption or "").strip()
    if m.document and field in ("words_import", "words_add"):
        if (m.document.file_size or 0) > 2_000_000:
            await m.answer(t(lang, "invalid"))
            return
        buf = await bot.download(m.document)
        text = buf.read().decode("utf-8", "ignore")
    ok = True
    reply = t(lang, "saved")

    if field in ("words_add", "words_import"):
        words = _split(text)
        added = st.add_words(words, uid)
        reply = f"{ic('ok')} +{added} ({len(words) - added} dup) → {len(st.words)}"
    elif field == "words_remove":
        reply = f"{ic('ok')} −{st.remove_words(_split(text))} → {len(st.words)}"
    elif field == "words_search":
        q = text.lower()
        hits = [w for w in st.words if q in w]
        reply = f"{ic('search')} {len(hits)}\n" + "\n".join(html.escape(w) for w in hits[:200])
    elif field == "english_users":
        ids = [] if text.lower() == "clear" else [v for x in _split(text) if (v := _int(x)) is not None]
        st.set("english_users", ids)
    elif field == "emergency_trigger_count" and (v := _num(text, 0, 10_000)) is not None:
        st.set("emergency_trigger_count", v)
        st.set("emergency_counters", {})
    elif field == "mention_threshold" and (v := _num(text, 1, 100)) is not None:
        st.set(field, v)
    elif field == "hashtag_threshold" and (v := _num(text, 1, 100)) is not None:
        st.set(field, v)
    elif field == "max_length" and (v := _num(text, 0, 10_000)) is not None:
        st.set(field, v)
    elif field == "alert_digest_seconds" and (v := _num(text, 2, 60)) is not None:
        st.set(field, v)
    elif field == "utc_offset" and (v := _num(text.replace("+", ""), -12, 14)) is not None:
        st.set(field, v)
    elif field == "flood":
        if text.lower() == "off":
            s["flags"]["anti_flood"] = False
            st.save_settings()
        else:
            pairs = [p.split(":") for p in text.replace(" ", "").split(",")]
            if pairs and all(len(p) == 2 and _num(p[0], 2, 1000) and _num(p[1], 1, 3600) for p in pairs):
                st.set("flood_thresholds", [[int(c), int(w)] for c, w in pairs])
            else:
                ok = False
    elif field == "duplicate":
        p = text.replace(" ", "").split(":")
        if len(p) == 2 and _num(p[0], 2, 100) and _num(p[1], 1, 86400):
            st.set("duplicate_repeat", int(p[0]))
            st.set("duplicate_window", int(p[1]))
        else:
            ok = False
    elif field == "link_whitelist":
        domains = [] if text.lower() == "clear" else [
            x.lower().removeprefix("https://").removeprefix("http://").strip("/") for x in _split(text)]
        if all(1 < len(x) < 200 and "." in x for x in domains):
            st.set("link_whitelist", domains)
            reply = f"{ic('ok')} {', '.join(domains) or '-'}"
        else:
            ok = False
    elif field == "quiet_hours":
        if text.lower() == "off":
            st.set("quiet_hours", None)
        else:
            p = text.replace(" ", "").split("-")
            if len(p) == 2 and _num(p[0], 0, 23) is not None and _num(p[1], 0, 23) is not None and p[0] != p[1]:
                st.set("quiet_hours", [int(p[0]), int(p[1])])
            else:
                ok = False
    elif field == "alert_chat":
        if text.lower() == "off":
            st.set("alert_chat_id", None)
        elif (v := _int(text)) is not None and v < 0:
            st.set("alert_chat_id", v)
        else:
            ok = False
    elif field == "alert_template" and text:
        st.set("alert_template", text[:2000])
    elif field == "emoji_set":
        pack = "" if text.lower() == "off" else text.rsplit("/", 1)[-1].strip()
        st.set("emoji_set", pack)
        n = await ic.load(bot, pack or guard.cfg.custom_emoji_set)
        reply = f"{ic('star')} {ic.pack or t(lang, 'off')}: {n}"
    elif field == "promote" and (v := _int(text)) is not None:
        from .commands import promote_cmd  # one code path for promotion

        await promote_cmd(m, CommandObject(command="promote", args=str(v)), guard)
        return
    elif field == "admin_id" and (a := st.admins.get(_int(text))):
        await m.answer(admin_detail_text(guard, a, lang), reply_markup=admin_detail_kb(a, lang))
        return
    elif field == "owner_add" and guard.is_primary(uid) and (v := _int(text)) is not None and v > 0:
        from .commands import add_owner

        await add_owner(m, guard, v)
        return
    elif field.startswith("sig:") and text and (target := _int(field[4:])) in st.admins:
        st.set_signature(text, target)
        st.audit(uid, "set_signature", target, None, text)
        reply = f"{ic('ok')} <b>{html.escape(text)}</b> → <code>{target}</code>"
    else:
        ok = False
    if ok:
        st.audit(uid, f"setting:{field}", None, None, text[:200])
        await m.answer(f"{ic('ok')} {reply}" if reply == t(lang, "saved") else reply[:4096])
    else:
        await m.answer(f"{ic('fail')} {t(lang, 'invalid')}")
