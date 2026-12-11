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

from .. import health, nsfw, scanner, sentinel
from ..constants import (ALERT_MODES, ALL_FLAGS, ENGLISH_MODES, EXTRA_FLAGS, IMAGE_MODES, NSFW_FLAGS, NSFW_LEVELS,
                         PROTECTION_FLAGS, PUNISHMENT_MODES, RULE_GROUPS, SENSITIVE_FLAGS, TELEGRAM_RIGHTS,
                         UNKNOWN_SIG_POLICIES, WATCH_FLAGS)
from ..guard import Guard
from ..i18n import t
from ..icons import ic
from ..metrics import metrics
from ..storage import Admin

router = Router(name="panel")
router.message.filter(F.chat.type == "private")

Btn = tuple  # (text, callback_data, icon | None)
GROUP_ICONS = {"text": "text", "media": "media", "quotes": "quotes", "extras": "extras", "languages": "english",
               "behaviour": "behaviour"}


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


_STATE_ICON = {"on": "on", "observe": "eye", "off": "off"}


def _rule(st, flag: str) -> str:
    """Icon of a protection rule: deletes / observe only / off."""
    return _STATE_ICON[st.rule_state(flag)]


def _legend(lang: str) -> str:
    return t(lang, "rules.legend", on=ic("on"), eye=ic("eye"), off=ic("off"))


def _radio(options, current: str, prefix: str, lang: str) -> list[list[Btn]]:
    return [[(t(lang, f"{prefix}.{k}"), f"{prefix}:{k}", "radio_on" if k == current else "radio_off")]
            for k in options]


def _h(icon: str, text: str) -> str:
    return f"{ic(icon)} {text}"


# ----------------------------------------------------------------- sections
# Where "Back" goes from each section.
PARENT = {"rules": "p:hp", "words": "p:hp", "img": "p:hp", "en": "p:hp", "pun": "p:hp", "samples": "p:hp",
          "em": "p:hs", "watch": "p:hs", "admins": "p:hs", "owners": "p:hs", "channels": "p:hs", "sig": "p:hs",
          "alerts": "p:hy", "adv": "p:hy", "publish": "p:hy", "hp": "p:main", "hs": "p:main", "hy": "p:main",
          "nsfw": "p:hp", "perf": "p:hy", "status": "p:hy"}
LINE = "━━━━━━━━━━━━━━"


def _active_rules(f: dict, observe: list | None = None) -> int:
    """Rules that actually delete (observe-only rules do not count)."""
    obs = set(observe or ())
    return sum(1 for x in PROTECTION_FLAGS if f[x] and x not in obs)


def main_view(guard: Guard, lang: str) -> tuple[str, InlineKeyboardMarkup]:
    """Dashboard: status at a glance, then three hubs."""
    s = guard.store.settings
    f = s["flags"]
    bad = sum(1 for c in guard.channel_ids if c in guard.unreachable)
    ch = f"{len(guard.channel_ids)}" + (f" · {t(lang, 'dash.need', n=bad)}" if bad else "")
    em = t(lang, "dash.on") if s["emergency_mode"] else t(lang, "dash.off")
    hs = "—" if guard.health_score is None else f"{guard.health_score}/100"
    lines = [
        f"{ic('shield')} {t(lang, 'dash.title')}", LINE,
        f"{ic('channels')} {t(lang, 'dash.channels')}: <b>{ch}</b>",
        f"{ic('rules')} {t(lang, 'dash.rules')}: <b>{_active_rules(f, s['observe'])}/{len(PROTECTION_FLAGS)}</b>",
        f"{ic('emergency' if s['emergency_mode'] else 'shield')} {t(lang, 'dash.emergency')}: <b>{em}</b>",
        f"{ic('ok')} {t(lang, 'dash.health')}: <b>{hs}</b>",
    ]
    if f["dry_run"]:
        lines.append(f"{ic('warn')} {t(lang, 'dash.dry')}")
    observed = [k for k in s["observe"] if f.get(k)]
    if observed:
        lines.append(f"{ic('eye')} {t(lang, 'dash.observe', n=len(observed))}")
    lines.append(LINE)
    rows = [
        [(t(lang, "hub.protection"), "p:hp", "shield"), (t(lang, "hub.security"), "p:hs", "lock"),
         (t(lang, "hub.system"), "p:hy", "advanced")],
        [(t(lang, "btn.health"), "hl", "ok"),
         (f"{t(lang, 'btn.quick_em')}: {em}", "p:em", "emergency" if s["emergency_mode"] else "shield")],
        [(t(lang, "btn.stats"), "lg:s", "stats"), (t(lang, "btn.logs"), "lg:v", "logs")],
        [(t(lang, "btn.lang"), "lang", "lang")],
    ]
    return "\n".join(lines), _kb(rows, lang, back=None)


def section(guard: Guard, name: str, lang: str) -> tuple[str, InlineKeyboardMarkup]:
    st, s = guard.store, guard.store.settings
    f = s["flags"]
    back = PARENT.get(name, "p:main")
    off = t(lang, "off")

    # ---------------------------------------------------------------- hubs
    if name == "hp":
        rows = [
            [(f"{t(lang, 'btn.rules')}  ({_active_rules(f, s['observe'])}/{len(PROTECTION_FLAGS)})", "p:rules", "rules")],
            [(t(lang, "btn.nsfw"), "p:nsfw", "nsfw")],
            [(f"{t(lang, 'btn.words')} ({len(st.words)})", "p:words", "words"),
             (f"{t(lang, 'btn.samples')} ({len(st.samples)})", "p:samples", "quotes")],
            [(t(lang, "btn.images"), "p:img", "images"), (t(lang, "btn.english"), "p:en", "english")],
            [(t(lang, "btn.punish"), "p:pun", "punish")],
        ]
        return _h("shield", t(lang, "hub.protection_title")), _kb(rows, lang, back)
    if name == "hs":
        em = t(lang, "dash.on") if s["emergency_mode"] else t(lang, "dash.off")
        rows = [
            [(f"{t(lang, 'btn.emergency')}: {em}", "p:em", "emergency")],
            [(t(lang, "btn.watch"), "p:watch", "lock")],
            [(f"{t(lang, 'btn.admins')} ({len(st.admins)})", "p:admins", "admins"),
             (f"{t(lang, 'btn.owners')} ({len(guard.owner_ids)})", "p:owners", "owners")],
            [(f"{t(lang, 'btn.channels')} ({len(guard.channel_ids)})", "p:channels", "channels"),
             (t(lang, "sig.title"), "p:sig", "user")],
        ]
        return _h("lock", t(lang, "hub.security_title")), _kb(rows, lang, back)
    if name == "hy":
        rows = [
            [(t(lang, "btn.alerts"), "p:alerts", "alerts"), (t(lang, "btn.advanced"), "p:adv", "advanced")],
            [(t(lang, "btn.publish"), "p:publish", "extras"), (t(lang, "btn.backup"), "bk", "backup")],
            [(t(lang, "btn.perf"), "p:perf", "perf"), (t(lang, "btn.status"), "p:status", "stats")],
            [(t(lang, "btn.health"), "hl", "ok")],
        ]
        return _h("advanced", t(lang, "hub.system_title")), _kb(rows, lang, back)

    # -------------------------------------------------------------- protection
    if name == "rules":
        rows = []
        for g, flags in RULE_GROUPS.items():
            on = sum(1 for x in flags if st.rule_state(x) == "on")
            seen = sum(1 for x in flags if st.rule_state(x) == "observe")
            extra = f" · {ic.plain('eye')}{seen}" if seen else ""
            rows.append([(f"{t(lang, 'g.' + g)}  ({on}/{len(flags)}{extra})", f"g:{g}", GROUP_ICONS[g])])
        return _h("rules", t(lang, "rules.title")) + "\n" + _legend(lang), _kb(rows, lang, back)
    if name.startswith("g:"):
        g = name[2:]
        flags = RULE_GROUPS.get(g, ())
        rows = [[(t(lang, f"f.{x}"), f"f:{x}", _rule(st, x))] for x in flags]
        rows.append([(t(lang, "btn.all_on"), f"ga:{g}:1", "on"), (t(lang, "btn.all_off"), f"ga:{g}:0", "off")])
        title = t(lang, "group.title", g=t(lang, "g." + g)) + "\n" + _legend(lang)
        return _h(GROUP_ICONS.get(g, "rules"), title), _kb(rows, lang, "p:rules")
    if name == "img":
        return _h("images", t(lang, "img.title")), _kb(_radio(IMAGE_MODES, s["image_mode"], "img", lang), lang, back)
    if name == "en":
        rows = _radio(ENGLISH_MODES, s["english_mode"], "en", lang)
        if s["english_mode"] == "selected_users":
            users = ", ".join(map(str, s["english_users"])) or "-"
            rows.append([(t(lang, "en.allowed", u=users[:40]), "in:english_users", "user")])
        return _h("english", t(lang, "en.title")), _kb(rows, lang, back)
    if name == "pun":
        return _h("punish", t(lang, "pun.title")), _kb(
            _radio(PUNISHMENT_MODES, s["punishment_mode"], "pun", lang), lang, back)
    if name == "words":
        rows = [
            [(t(lang, "words.enabled"), "w:toggle", _tick(s["forbidden_words_enabled"]))],
            [(t(lang, "words.export"), "w:export", "export"), (t(lang, "words.search"), "in:words_search", "search")],
            [(t(lang, "words.add"), "in:words_add", "add"), (t(lang, "words.remove"), "in:words_remove", "remove")],
            [(t(lang, "words.import"), "in:words_import", "import")],
        ]
        return _h("words", t(lang, "words.title", n=len(st.words))), _kb(rows, lang, back)
    if name == "samples":
        rows = [
            [(t(lang, "f.anti_similar"), "fs:anti_similar", _rule(st, "anti_similar"))],
            [(t(lang, "samples.threshold", n=int(s["similarity_threshold"] * 100)), "in:similarity_threshold", "behaviour")],
            [(t(lang, "samples.clear"), "sm:clear", "remove"),
             (t(lang, "samples.clear_media", n=len(st.media_raid)), "nm:raid", "remove")],
        ]
        title = t(lang, "samples.title", n=len(st.samples)) + "\n" + t(lang, "samples.media", n=len(st.media_raid))
        return _h("quotes", title), _kb(rows, lang, back)

    # ---------------------------------------------------------------- security
    if name == "em":
        trig = s["emergency_trigger_count"]
        auto = t(lang, "em.auto_val", t=trig) if trig else t(lang, "em.auto_off")
        rows = [
            [(t(lang, "em.on") if s["emergency_mode"] else t(lang, "em.off"), "em:toggle",
              "emergency" if s["emergency_mode"] else "shield")],
            [(t(lang, "em.auto", v=auto), "in:emergency_trigger_count", "clock")],
        ]
        return _h("emergency", t(lang, "em.title")), _kb(rows, lang, back)
    if name == "watch":
        saved = [k for k in s["identity"] if int(k) in guard.channel_ids]
        snap = ", ".join(html.escape(s["identity"][k]["title"] or k) for k in saved) or t(lang, "identity.none")
        count, window = s["mass_ban_threshold"]
        rows = [[(t(lang, f"f.{x}"), f"f:{x}", _tick(f[x]))] for x in WATCH_FLAGS]
        rows.insert(2, [(t(lang, "watch.bans", n=count, s=window), "in:mass_ban_threshold", "behaviour")])
        rows.append([(t(lang, "watch.save"), "id:save", "backup")])
        return _h("lock", t(lang, "watch.title", snap=snap)), _kb(rows, lang, back)
    if name == "sig":
        rows = [[(t(lang, f"sig.{k}"), f"sig:{k}", "radio_on" if k == s["unknown_signature_policy"] else "radio_off")]
                for k in UNKNOWN_SIG_POLICIES]
        return _h("user", f"<b>{t(lang, 'sig.title')}</b>"), _kb(rows, lang, back)
    if name == "admins":
        return admins_text(guard, lang), admins_kb(guard, lang)
    if name == "owners":
        return owners_text(guard, lang), owners_kb(guard, lang)
    if name == "channels":
        rows = [[(t(lang, "channels.remove", c=c), f"c:del:{c}", "remove")] for c in guard.channel_ids]
        listing = "\n".join(f"{ic('warn' if c in guard.unreachable else 'channels')} <code>{c}</code>"
                            for c in guard.channel_ids) or t(lang, "channels.none")
        return _h("channels", t(lang, "channels.title") + "\n\n" + listing), _kb(rows, lang, back)

    # ------------------------------------------------------------------ system
    if name == "alerts":
        rows = _radio(ALERT_MODES, s["alert_mode"], "al", lang)
        rows += [
            [(t(lang, "alerts.digest_delay", n=s["alert_digest_seconds"]), "in:alert_digest_seconds", "clock")],
            [(t(lang, "alerts.public"), "al_public", _tick(s["public_alerts"]))],
            [(t(lang, "alerts.chat", v=s["alert_chat_id"] or t(lang, "alerts.private")), "in:alert_chat", "alerts")],
            [(t(lang, "alerts.template"), "in:alert_template", "extras"), (t(lang, "alerts.reset"), "set:reset_tpl", "back")],
        ]
        return _h("alerts", t(lang, "alerts.title") + "\n" + t(lang, "alerts.mode")), _kb(rows, lang, back)
    if name == "adv":
        q = s["quiet_hours"]
        ocr_label = t(lang, "f.ocr_images") if sentinel.ocr_available() else t(lang, "adv.ocr_missing")
        rows = [
            [(t(lang, "f.dry_run"), "f:dry_run", _tick(f["dry_run"]))],
            [(t(lang, "adv.flood", v=_pairs(s["flood_thresholds"]) or off), "in:flood", "behaviour")],
            [(t(lang, "adv.dup", r=s["duplicate_repeat"], w=s["duplicate_window"]), "in:duplicate", "behaviour")],
            [(t(lang, "adv.mentions", n=s["mention_threshold"]), "in:mention_threshold", "user"),
             (t(lang, "adv.hashtags", n=s["hashtag_threshold"]), "in:hashtag_threshold", "text")],
            [(t(lang, "adv.maxlen", v=s["max_length"] or t(lang, "unlimited")), "in:max_length", "text"),
             (t(lang, "adv.emoji_max", v=s["max_emoji"] or t(lang, "unlimited")), "in:max_emoji", "star")],
            [(t(lang, "adv.whitelist", n=len(s["link_whitelist"])), "in:link_whitelist", "link")],
            [(t(lang, "adv.quiet", v=f"{q[0]}-{q[1]}" if q else off), "in:quiet_hours", "clock"),
             (t(lang, "adv.tz", v=f"{s['utc_offset']:+g}"), "in:utc_offset", "clock")],
            [(t(lang, "f.daily_report"), "f:daily_report", _tick(f["daily_report"])),
             (t(lang, "adv.report_hour", v=s["daily_report_hour"]), "in:daily_report_hour", "clock")],
            [(t(lang, "f.archive_posts"), "f:archive_posts", _tick(f["archive_posts"])),
             (t(lang, "adv.archive", v=s["archive_chat_id"] or off), "in:archive_chat_id", "backup")],
            [(ocr_label, "f:ocr_images" if sentinel.ocr_available() else "noop", _tick(f["ocr_images"]))],
            [(t(lang, "f.live_monitor"), "f:live_monitor", _tick(f["live_monitor"]))],
            [(t(lang, "adv.emoji", v=ic.pack or off), "in:emoji_set", "star")],
        ]
        return _h("advanced", t(lang, "adv.title")), _kb(rows, lang, back)
    if name == "publish":
        return _h("extras", t(lang, "pub.title", n=len(guard.pending))), _kb([], lang, back)
    if name == "nsfw":
        return nsfw_view(guard, lang)
    if name == "status":
        from ..monitor import Monitor

        mon = guard.monitor or Monitor(guard)
        rows = [[(t(lang, "btn.refresh"), "p:status", "refresh")]]
        return mon.render(lang), _kb(rows, lang, back)
    if name == "perf":
        rows = [[(t(lang, "btn.refresh"), "p:perf", "refresh"), (t(lang, "perf.reset"), "perf:reset", "remove")]]
        return perf_text(guard, lang), _kb(rows, lang, back)
    return main_view(guard, lang)


def nsfw_view(guard: Guard, lang: str) -> tuple[str, InlineKeyboardMarkup]:
    st, s = guard.store, guard.store.settings
    f = s["flags"]
    if not nsfw.engine.available():
        status = t(lang, "nsfw.missing")
    else:
        status = t(lang, "nsfw.ready", m=t(lang, f"nsfw.models{nsfw.models_present()}"))
    lines = [
        _h("nsfw", t(lang, "nsfw.title")) + "\n" + _legend(lang), LINE, status,
        t(lang, "nsfw.counts", s=st.stats.get("nsfw_scanned", 0), d=st.stats.get("nsfw", 0)),
        t(lang, "nsfw.marks", b=len(st.media_bad), o=len(st.media_ok)), LINE,
        f"<i>{t(lang, 'nsfw.covers')}</i>", "", f"{ic('info')} {t(lang, 'nsfw.try')}", "",
        f"<b>{t(lang, 'nsfw.level')}</b>",
    ]
    rows = [[(t(lang, "f.block_nsfw"), "f:block_nsfw", _rule(st, "block_nsfw"))]]
    rows += _radio(NSFW_LEVELS, s["nsfw_level"], "nl", lang)
    rows += [
        [(t(lang, "f.nsfw_video"), "f:nsfw_video", _tick(f["nsfw_video"]))],
        [(t(lang, "f.nsfw_emergency"), "f:nsfw_emergency", _tick(f["nsfw_emergency"]))],
        [(t(lang, "nsfw.clear_bad", n=len(st.media_bad)), "nm:bad", "remove"),
         (t(lang, "nsfw.clear_ok", n=len(st.media_ok)), "nm:ok", "remove")],
    ]
    return "\n".join(lines), _kb(rows, lang, PARENT["nsfw"])


def _ms(v: float) -> str:
    if v < 1:
        return f"{v * 1000:.0f}µs"
    return f"{v:.0f}ms" if v < 1000 else f"{v / 1000:.1f}s"


def _span(seconds: float, lang: str) -> str:
    h, m = int(seconds // 3600), int(seconds % 3600 // 60)
    d, h = divmod(h, 24)
    unit = ("ي", "س", "د") if lang == "ar" else ("d", "h", "m")
    return (f"{d}{unit[0]} " if d else "") + f"{h}{unit[1]} {m}{unit[2]}"


def perf_text(guard: Guard, lang: str) -> str:
    out = [_h("perf", t(lang, "perf.title")), t(lang, "perf.uptime", v=_span(time.time() - metrics.started, lang)), LINE]
    rows = []
    if ev := metrics.summary("eval_us"):
        rows.append(t(lang, "perf.eval", m=_ms(ev[1] / 1000), p=_ms(ev[2] / 1000)))
    if rc := metrics.summary("react_ms"):
        rows.append(t(lang, "perf.react", m=_ms(rc[1]), p=_ms(rc[2])))
    if dl := metrics.summary("delete_ms"):
        rows.append(t(lang, "perf.delete", m=_ms(dl[1]), p=_ms(dl[2])))
    if lag := metrics.summary("lag_s"):
        rows.append(t(lang, "perf.lag", m=f"{lag[1]:.1f}s"))
    if nm := metrics.summary("nsfw_ms"):
        d = metrics.summary("dl_ms")
        sc = metrics.summary("scan_ms")
        rows.append(t(lang, "perf.nsfw", m=_ms(nm[1]), d=_ms(d[1]) if d else "-", s=_ms(sc[1]) if sc else "-"))
        c = metrics.counts
        rows.append(t(lang, "perf.counts", n=c["nsfw_images"], c=c["nsfw_cache"], k=c["scan_skipped"]))
    if oc := metrics.summary("ocr_ms"):
        rows.append(t(lang, "perf.ocr", m=_ms(oc[1])))
    out += [f"{ic.plain('perf')} {r}" for r in rows] or [t(lang, "perf.none")]
    if metrics.counts["observed"]:
        out.append(f"{ic('eye')} {t(lang, 'perf.observed', n=metrics.counts['observed'])}")
    out.append(LINE)
    fb = guard.store.feedback_stats()
    if fb:
        ok, bad = sum(r[1] for r in fb), sum(r[2] for r in fb)
        out.append(t(lang, "perf.acc", ok=ok, bad=bad))
        for code, good, wrong in fb[:10]:
            pct = round(100 * good / max(1, good + wrong))
            out.append(f"  {ic.plain('ok' if pct >= 90 else 'warn')} {html.escape(t(lang, code))}: "
                       f"{good}/{good + wrong} ({pct}%)")
    else:
        out.append(t(lang, "perf.acc_none"))
    if metrics.hits:
        out += [LINE, t(lang, "perf.hits")]
        out += [f"  {ic.plain('remove')} {html.escape(t(lang, code))}: {n}" for code, n in metrics.hits.most_common(6)]
    return "\n".join(out)


def _pairs(pairs: list) -> str:
    return ", ".join(f"{c}/{w}s" for c, w in pairs)


def admins_kb(guard: Guard, lang: str) -> InlineKeyboardMarkup:
    rows = [[(a.name or str(a.user_id), f"a:{a.user_id}", "frozen" if a.restricted else "admins")]
            for a in guard.store.admins.values()]
    rows.append([(t(lang, "admins.promote"), "in:promote", "add"), (t(lang, "admins.by_id"), "in:admin_id", "search")])
    return _kb(rows, lang, "p:hs")


def admin_detail_kb(a: Admin, lang: str) -> InlineKeyboardMarkup:  # noqa: D103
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
    return _kb(rows, lang, "p:hs")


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
READ_ONLY = ("lg:", "lang", "x", "noop", "pubc:", "help")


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
        group = RULE_GROUPS.get(g, ())
        for flag in group:
            s["flags"][flag] = val == "1"
        s["observe"] = [k for k in s["observe"] if k not in group]
        st.save_settings()
        st.audit(uid, "flags_group", None, None, f"{g}={val}")
        if val == "0" and set(RULE_GROUPS.get(g, ())) & set(SENSITIVE_FLAGS):
            guard.spawn(guard.notify_change(uid, lambda lg: t(lg, "sens.off", x=t(lg, f"g.{g}"))))
        await _show(cq, section(guard, f"g:{g}", lang))
    elif kind in ("f", "fs") and arg in ALL_FLAGS:
        if arg == "ocr_images" and not sentinel.ocr_available():
            await cq.answer(t(lang, "adv.ocr_missing"), show_alert=True)
            return
        if arg in PROTECTION_FLAGS:  # three states: deletes -> observe only -> off
            state = st.cycle_rule(arg)
            st.audit(uid, "rule", None, None, f"{arg}={state}")
            if arg in SENSITIVE_FLAGS and state != "on":
                key = "sens.observe" if state == "observe" else "sens.off"
                guard.spawn(guard.notify_change(uid, lambda lg: t(lg, key, x=t(lg, f"f.{arg}"))))
        else:
            new = st.toggle_flag(arg)
            st.audit(uid, "flag", None, None, f"{arg}={new}")
            if (arg in SENSITIVE_FLAGS and not new) or (arg == "dry_run" and new):
                key = "sens.on" if new else "sens.off"
                guard.spawn(guard.notify_change(uid, lambda lg: t(lg, key, x=t(lg, f"f.{arg}"))))
        if kind == "fs":
            target = "samples"
        elif arg in NSFW_FLAGS:
            target = "nsfw"
        elif arg in WATCH_FLAGS:
            target = "watch"
        elif arg in EXTRA_FLAGS:
            target = "adv"
        else:
            target = "g:" + next(g for g, flags in RULE_GROUPS.items() if arg in flags)
        await _show(cq, section(guard, target, lang))
    elif kind == "nl" and arg in NSFW_LEVELS:
        before = s["nsfw_level"]
        st.set("nsfw_level", arg)
        st.audit(uid, "nsfw_level", None, None, arg)
        weaker = before in NSFW_LEVELS and NSFW_LEVELS.index(arg) > NSFW_LEVELS.index(before)  # towards "relaxed"
        if weaker:
            guard.spawn(guard.notify_change(uid, lambda lg: t(lg, "sens.nsfw_level", x=t(lg, f"nl.{arg}"))))
        await _show(cq, section(guard, "nsfw", lang))
    elif kind == "nm" and arg in ("bad", "ok", "raid"):
        n = st.clear_media_marks({"bad": 1, "ok": 0, "raid": 2}[arg])
        st.audit(uid, "nsfw_marks_clear", None, True, f"{arg}:{n}")
        await _show(cq, section(guard, "samples" if arg == "raid" else "nsfw", lang))
    elif data == "perf:reset":
        metrics.reset()
        await _show(cq, section(guard, "perf", lang))
    elif kind == "fb":
        await on_feedback(cq, guard, arg, lang)
        return
    elif kind == "sig" and arg in UNKNOWN_SIG_POLICIES:
        st.set("unknown_signature_policy", arg)
        st.audit(uid, "unknown_signature_policy", None, None, arg)
        if arg == "alert":
            guard.spawn(guard.notify_change(uid, lambda lg: t(lg, "sens.sig_weak")))
        await _show(cq, section(guard, "sig", lang))
    elif data == "hl":
        await cq.answer(t(lang, "working"))
        text = await health.report(guard, lang)
        guard.health_score = await health.score(guard)
        await cq.message.answer(text)
        return
    elif data == "id:save":
        await cq.answer(t(lang, "working"))
        n = await sentinel.snapshot_all(guard)
        st.audit(uid, "identity_snapshot", None, True, str(n))
        await cq.message.answer(f"{ic('ok')} {t(lang, 'identity.saved', n=n)}")
        await _show(cq, section(guard, "watch", lang))
        return
    elif data.startswith("id:keep:"):
        chat = _int(data[8:])
        try:
            done = chat is not None and await sentinel.keep_attempted(guard, chat)
        except TelegramBadRequest as e:
            await cq.answer(t(lang, "refused", r=e.message)[:200], show_alert=True)
            return
        st.audit(uid, "identity_keep", chat, done)
        await cq.answer(t(lang, "saved") if done else t(lang, "pub.gone"), show_alert=not done)
        if done:
            await cq.message.edit_reply_markup(reply_markup=None)
        return
    elif data == "sm:clear":
        st.clear_samples()
        st.audit(uid, "samples_clear", None, True)
        guard.spawn(guard.notify_change(uid, lambda lg: t(lg, "sens.samples_cleared")))
        await _show(cq, section(guard, "samples", lang))
    elif data == "noop":
        pass
    elif data == "help":
        from ..i18n import help_text

        await cq.message.answer(help_text(lang))
    elif kind in ("pub", "pubc"):
        from .publish import on_publish_callback

        await on_publish_callback(cq, guard, data, lang)
        return
    elif kind in ("img", "en", "pun", "al"):
        options, key, sec = {"img": (IMAGE_MODES, "image_mode", "img"), "en": (ENGLISH_MODES, "english_mode", "en"),
                             "pun": (PUNISHMENT_MODES, "punishment_mode", "pun"),
                             "al": (ALERT_MODES, "alert_mode", "alerts")}[kind]
        if arg in options:
            st.set(key, arg)
            st.audit(uid, key, None, None, arg)
            if key == "punishment_mode" and arg == "delete_only":
                guard.spawn(guard.notify_change(uid, lambda lg: t(lg, "sens.pun_weak")))
        await _show(cq, section(guard, sec, lang))
    elif data == "em:toggle":
        on = not s["emergency_mode"]
        await cq.answer(t(lang, "working"))
        results = await guard.set_emergency(on, uid, "Panel toggle")
        await cq.message.answer(emergency_report(on, results, lang))
        if not on:
            guard.spawn(guard.notify_change(uid, lambda lg: t(lg, "sens.em_off")))
        await _show(cq, section(guard, "em", lang))
        return
    elif data == "al_public":
        st.set("public_alerts", not s["public_alerts"])
        await _show(cq, section(guard, "alerts", lang))
    elif data == "w:toggle":
        st.set("forbidden_words_enabled", not s["forbidden_words_enabled"])
        st.audit(uid, "forbidden_words", None, None, str(s["forbidden_words_enabled"]))
        if not s["forbidden_words_enabled"]:
            guard.spawn(guard.notify_change(uid, lambda lg: t(lg, "sens.off", x=t(lg, "btn.words"))))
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
            guard.spawn(guard.notify_change(uid, lambda lg: t(lg, "sens.channel_removed")))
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


async def on_feedback(cq: CallbackQuery, guard: Guard, arg: str, lang: str) -> None:
    """Correct / Mistake under an alert, and Repost after a mistake."""
    ref, _, act = arg.rpartition(":")
    info = guard.feedback.get(ref)
    if info is None:
        await cq.answer(t(lang, "fb.expired"), show_alert=True)
        await cq.message.edit_reply_markup(reply_markup=None)
        return
    st, uid = guard.store, cq.from_user.id
    if act in ("1", "0"):
        if info.get("judged"):
            await cq.answer(t(lang, "fb.done"))
            return
        good = act == "1"
        info["judged"] = True
        st.add_feedback(info["code"], good, uid)
        media = info["code"] == "v.nsfw" and info.get("fuid")
        if media:
            st.mark_media(info["fuid"], info.get("hash"), good, uid)
            scanner._cache.pop(info["fuid"], None)
        unlearned = not good and info.get("learned")
        if unlearned:  # a false raid alarm: forget its text and pictures
            scanner.unlearn_raid(guard, info["learned"])
            info["learned"] = None
        markup = None
        if not good and info.get("restore") and not info.get("restored"):
            b = InlineKeyboardBuilder()
            b.row(ic.button(t(lang, "fb.restore"), f"fb:{ref}:r", "restore"))
            markup = b.as_markup()
        await cq.message.edit_reply_markup(reply_markup=markup)
        key = "fb.saved_good" if good else ("fb.saved_bad_media" if media else
                                            "fb.saved_bad_raid" if unlearned else "fb.saved_bad")
        await cq.answer(t(lang, key))
    elif act == "r" and info.get("restore") and not info.get("restored"):
        try:
            await scanner.restore(guard, info["chat"], info["restore"])
        except TelegramBadRequest as e:
            await cq.answer(t(lang, "refused", r=e.message)[:200], show_alert=True)
            return
        info["restored"] = True
        st.audit(uid, "repost_false_positive", info["chat"], True, info["code"])
        await cq.message.edit_reply_markup(reply_markup=None)
        await cq.answer(t(lang, "fb.restored"))
    else:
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
    elif field == "max_emoji" and (v := _num(text, 0, 200)) is not None:
        st.set(field, v)
    elif field == "daily_report_hour" and (v := _num(text, 0, 23)) is not None:
        st.set(field, v)
    elif field == "similarity_threshold" and (v := _num(text.rstrip("%"), 40, 95)) is not None:
        st.set(field, v / 100)
    elif field == "mass_ban_threshold":
        p = text.replace(" ", "").split(":")
        if len(p) == 2 and _num(p[0], 2, 500) and _num(p[1], 5, 3600):
            st.set("mass_ban_threshold", [int(p[0]), int(p[1])])
        else:
            ok = False
    elif field == "archive_chat_id":
        if text.lower() == "off":
            st.set("archive_chat_id", None)
            s["flags"]["archive_posts"] = False
            st.save_settings()
        elif (v := _int(text)) is not None and v < 0 and not guard.is_protected_channel(v):
            st.set("archive_chat_id", v)
        else:
            ok = False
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
