"""Private-chat commands. Channel posts carry no sender, so every management
action happens here, in a DM with the bot."""
from __future__ import annotations

import html
import json

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import Message

from ..constants import DEFAULT_RIGHTS, TELEGRAM_RIGHTS
from ..engine import Actor, evaluate
from ..guard import Guard
from ..i18n import help_text, t
from ..icons import ic
from ..storage import Admin
from . import panel

router = Router(name="commands")
router.message.filter(F.chat.type == "private")


def _uid(arg: str | None) -> int | None:
    first = (arg or "").split(maxsplit=1)[0] if arg else ""
    return int(first) if first.lstrip("-").isdigit() else None


def _rights_text(rights: dict, lang: str) -> str:
    return ", ".join(t(lang, f"r.{k}") for k in TELEGRAM_RIGHTS if rights.get(k)) or "-"


def L(m: Message, guard: Guard) -> str:  # noqa: N802
    return guard.lang(m.from_user.id)


async def _deny(m: Message, guard: Guard, key: str) -> bool:
    await m.answer(f"{ic('lock')} {t(L(m, guard), key)}")
    return True


async def _need_channel(m: Message, guard: Guard) -> bool:
    if not guard.channel_ids:
        await m.answer(f"{ic('warn')} {t(L(m, guard), 'no_channels')}")
        return True
    return False


async def _need_owner(m: Message, guard: Guard, channel: bool = True) -> bool:
    if not guard.is_owner(m.from_user.id):
        return await _deny(m, guard, "deny.owner")
    return channel and await _need_channel(m, guard)


async def _need_staff(m: Message, guard: Guard) -> bool:
    if not guard.is_staff(m.from_user.id):
        return await _deny(m, guard, "deny.staff")
    return await _need_channel(m, guard)


async def _rights_warning(guard: Guard) -> str:
    missing = []
    for c in guard.channel_ids:
        lost = [r for r, ok in (await guard.bot_rights(c, force=True)).items() if not ok]
        if lost:
            missing.append(f"<code>{c}</code>: {', '.join(lost)}")
    return ("\n\n" + ic("warn") + " " + "\n".join(missing)) if missing else ""


# ----------------------------------------------------------- everyone
@router.message(CommandStart())
async def start(m: Message, guard: Guard) -> None:
    """Welcome with one-tap buttons instead of a wall of commands."""
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    lang = L(m, guard)
    b = InlineKeyboardBuilder()
    if guard.is_owner(m.from_user.id):
        b.row(ic.button(t(lang, "btn.panel_open"), "p:main", "shield"), ic.button(t(lang, "btn.health"), "hl", "ok"))
    else:
        b.row(ic.button(t(lang, "btn.stats"), "lg:s", "stats"), ic.button(t(lang, "btn.logs"), "lg:v", "logs"))
    b.row(ic.button(t(lang, "btn.help"), "help", "info"), ic.button(t(lang, "btn.lang"), "lang", "lang"))
    await m.answer(f"{ic('shield')} {t(lang, 'start')}", reply_markup=b.as_markup())


@router.message(Command("help"))
async def help_(m: Message, guard: Guard) -> None:
    await m.answer(help_text(L(m, guard)))


@router.message(Command("lang"))
async def lang_cmd(m: Message, guard: Guard) -> None:
    guard.store.set_lang(m.from_user.id, "en" if L(m, guard) == "ar" else "ar")
    await m.answer(f"{ic('lang')} {t(L(m, guard), 'lang.set')}")


@router.message(Command("stats"))
async def stats_cmd(m: Message, guard: Guard) -> None:
    if not await _need_staff(m, guard):
        await m.answer(panel.stats_text(guard, L(m, guard)))


@router.message(Command("logs"))
async def logs_cmd(m: Message, guard: Guard) -> None:
    if not await _need_staff(m, guard):
        await m.answer(panel.violations_text(guard, L(m, guard)))
        await m.answer(panel.audit_text(guard, L(m, guard)))


@router.message(Command("check"))
async def check_cmd(m: Message, guard: Guard) -> None:
    if await _need_staff(m, guard):
        return
    blocks = []
    for c in guard.channel_ids:
        rights = await guard.bot_rights(c, force=True)
        lines = [f"{ic.plain('ok' if ok else 'fail')} <code>{r}</code>" for r, ok in rights.items()]
        blocks.append(f"{ic('channels')} <b>{html.escape(await guard.title(c))}</b> <code>{c}</code>\n" + "\n".join(lines))
    mode = "webhook" if guard.cfg.use_webhook else "polling"
    await m.answer("\n\n".join(blocks) + f"\n\n{ic('info')} {mode} · admins {len(guard.store.admins)} · "
                   f"words {len(guard.store.words)} · owners {len(guard.owner_ids)}")


# ------------------------------------------------------------- owners
@router.message(Command("panel", "settings"))
async def panel_cmd(m: Message, guard: Guard) -> None:
    if not await _need_owner(m, guard, channel=False):
        text, kb = panel.main_view(guard, L(m, guard))
        await m.answer(text, reply_markup=kb)


@router.message(Command("test"))
async def test_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    """Dry run: which rule would this content break? Nothing is deleted."""
    if await _need_owner(m, guard, channel=False):
        return
    lang = L(m, guard)
    target = m.reply_to_message
    if target is None and command.args:
        target = m.model_copy(update={"text": command.args, "entities": None, "reply_to_message": None})
    if target is None:
        await m.answer(t(lang, "test.usage"))
        return
    v = evaluate(target, Actor("anonymous"), guard.store, None)
    await m.answer(f"{ic('fail')} {t(lang, 'test.hit', v=html.escape(v.label(lang)))}" if v
                   else f"{ic('ok')} {t(lang, 'test.clean')}")


@router.message(Command("scan"))
async def scan_cmd(m: Message, guard: Guard) -> None:
    """Porn-filter test: full scores for a picture/video, nothing is deleted.
    Send media with the caption /scan, or reply /scan to media."""
    if await _need_owner(m, guard, channel=False):
        return
    from .. import nsfw, scanner

    lang = L(m, guard)
    if not nsfw.engine.available():
        await m.answer(f"{ic('warn')} {t(lang, 'scan.unavailable')}")
        return
    target = m if scanner.has_visual(m) else m.reply_to_message
    if target is None or not scanner.has_visual(target):
        await m.answer(f"{ic('info')} {t(lang, 'scan.usage')}")
        return
    results = await scanner.explain(guard, target)
    if not results:
        await m.answer(f"{ic('info')} {t(lang, 'scan.none')}")
        return
    level = guard.store.settings["nsfw_level"]
    lines = [f"{ic('nsfw')} " + t(lang, "scan.title", lv=t(lang, f"nl.{level}").split(":")[0]), panel.LINE]

    def verdict(score, lv: str) -> str:
        return t(lang, "scan.delete") if score.at(lv) >= nsfw.LEVELS[lv] else t(lang, "scan.keep")

    for tg, score, ms, text in results:
        risk = score.at(level)
        mark = "fail" if risk >= nsfw.LEVELS[level] else "ok"
        part = score.part.replace("_EXPOSED", "").replace("_", " ").lower() or "-"
        lines += [
            f"{ic(mark)} " + t(lang, "scan.item", k=t(lang, f"kind.{tg.kind}"), r=round(risk * 100),
                                d=verdict(score, level)),
            "   " + t(lang, "scan.parts", p=part, s=round(score.part_score * 100), x=round(score.porn * 100),
                       y=round(score.sexy * 100)),
            "   " + t(lang, "scan.levels", a=verdict(score, "strict"), b=verdict(score, "balanced"),
                       c=verdict(score, "relaxed")),
            f"   {ic.plain('clock')} {ms:.0f}ms" + (f" · {score.frames}f" if score.frames > 1 else ""),
        ]
        if text:
            lines.append("   " + t(lang, "scan.text", x=html.escape(" ".join(text.split())[:200])))
    await m.answer("\n".join(lines))


@router.message(Command("status"))
async def status_cmd(m: Message, guard: Guard) -> None:
    if not await _need_owner(m, guard, channel=False):
        text, kb = panel.section(guard, "status", L(m, guard))
        await m.answer(text, reply_markup=kb)


@router.message(Command("perf"))
async def perf_cmd(m: Message, guard: Guard) -> None:
    if not await _need_owner(m, guard, channel=False):
        text, kb = panel.section(guard, "perf", L(m, guard))
        await m.answer(text, reply_markup=kb)


@router.message(Command("health", "setup"))
async def health_cmd(m: Message, guard: Guard) -> None:
    if await _need_owner(m, guard, channel=False):
        return
    from .. import health

    await m.answer(await health.report(guard, L(m, guard)))
    guard.health_score = await health.score(guard)


@router.message(Command("learn"))
async def learn_cmd(m: Message, guard: Guard) -> None:
    """Reply to a raid post (sent or forwarded to the bot) to save it as a sample."""
    if await _need_owner(m, guard, channel=False):
        return
    lang = L(m, guard)
    src = m.reply_to_message
    if src is None:
        await m.answer(f"{ic('info')} {t(lang, 'samples.usage')}")
        return
    from .. import scanner

    learned = await scanner.learn_raid(guard, src, m.from_user.id)
    if learned["sample"] or learned["media"]:
        await m.answer(f"{ic('ok')} " + t(lang, "samples.learned", n=len(guard.store.samples),
                                           k=len(learned["media"])))
    else:
        await m.answer(f"{ic('warn')} {t(lang, 'samples.exists')}")


@router.message(Command("snapshot"))
async def snapshot_cmd(m: Message, guard: Guard) -> None:
    if await _need_owner(m, guard):
        return
    from .. import sentinel

    n = await sentinel.snapshot_all(guard)
    guard.store.audit(m.from_user.id, "identity_snapshot", None, True, str(n))
    await m.answer(f"{ic('ok')} {t(L(m, guard), 'identity.saved', n=n)}")


@router.message(Command("repost"))
async def repost_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    if await _need_owner(m, guard):
        return
    lang = L(m, guard)
    n = _uid(command.args)
    if not n or n <= 0 or not guard.store.settings["archive_chat_id"]:
        await m.answer(t(lang, "repost.usage"))
        return
    from .. import sentinel

    done = 0
    for c in guard.channel_ids:
        done += await sentinel.repost(guard, c, min(n, 500))
    guard.store.audit(m.from_user.id, "repost", None, True, str(done))
    await m.answer(f"{ic('ok')} {t(lang, 'repost.done', n=done)}")


@router.message(Command("emergency"))
async def emergency_cmd(m: Message, guard: Guard) -> None:
    if await _need_owner(m, guard):
        return
    on = not guard.store.settings["emergency_mode"]
    results = await guard.set_emergency(on, m.from_user.id, "Manual /emergency")
    await m.answer(panel.emergency_report(on, results, L(m, guard)) + await _rights_warning(guard))
    if not on:
        await guard.notify_change(m.from_user.id, lambda lg: t(lg, "sens.em_off"))


@router.message(Command("admins"))
async def admins_cmd(m: Message, guard: Guard) -> None:
    if not await _need_owner(m, guard, channel=False):
        lang = L(m, guard)
        await m.answer(panel.admins_text(guard, lang), reply_markup=panel.admins_kb(guard, lang))


@router.message(Command("channels"))
async def channels_cmd(m: Message, guard: Guard) -> None:
    if not await _need_owner(m, guard, channel=False):
        text, kb = panel.section(guard, "channels", L(m, guard))
        await m.answer(text, reply_markup=kb)


@router.message(Command("backup"))
async def backup_cmd(m: Message, guard: Guard) -> None:
    if not await _need_owner(m, guard, channel=False):
        await panel.send_backup(guard, m, L(m, guard))


@router.message(Command("restore"))
async def restore_cmd(m: Message, guard: Guard, bot: Bot) -> None:
    if await _need_owner(m, guard, channel=False):
        return
    lang = L(m, guard)
    doc = (m.reply_to_message.document if m.reply_to_message else None) or m.document
    if doc is None or (doc.file_size or 0) > 5_000_000:
        await m.answer(f"{ic('fail')} {t(lang, 'backup.bad')}")
        return
    try:
        data = json.loads((await bot.download(doc)).read().decode("utf-8"))
        # Only primary owners may bring in owners.
        if not guard.is_primary(m.from_user.id):
            data["co_owners"] = []
        a, w, o = guard.store.import_backup(data, m.from_user.id)
    except (ValueError, KeyError, TypeError):
        await m.answer(f"{ic('fail')} {t(lang, 'backup.bad')}")
        return
    guard.store.audit(m.from_user.id, "restore_backup", None, True, f"{a} admins, {w} words, {o} owners")
    await guard.notify_change(m.from_user.id, lambda lg: t(lg, "sens.restore"))
    await m.answer(f"{ic('ok')} {t(lang, 'backup.restored', a=a, w=w, o=o)}")


@router.message(Command("promote"))
async def promote_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    if await _need_owner(m, guard):
        return
    lang = L(m, guard)
    uid = _uid(command.args)
    if uid is None or uid <= 0:
        await m.answer("/promote <code>user_id</code>")
        return
    if guard.is_owner(uid):
        await m.answer(f"{ic('owners')} {uid}")
        return
    name = ""
    for c in guard.channel_ids:
        try:
            name = (await m.bot.get_chat_member(c, uid)).user.full_name
            break
        except Exception:  # noqa: BLE001,S112 - the name is cosmetic
            continue
    a = guard.store.admins.get(uid) or Admin(uid, name, dict(DEFAULT_RIGHTS), False, m.from_user.id, m.date.timestamp())
    a.name = name or a.name
    a.restricted = False
    guard.store.save_admin(a)
    ok, resp = await guard.apply_rights(uid, a.rights)
    guard.store.audit(m.from_user.id, "promote", uid, ok, resp)
    who = html.escape(a.name or str(uid))
    if ok:
        await m.answer(f"{ic('ok')} <b>{who}</b>: {_rights_text(a.rights, lang)}")
    else:
        await m.answer(f"{ic('warn')} {t(lang, 'refused', r=html.escape(resp))}" + await _rights_warning(guard))


@router.message(Command("demote"))
async def demote_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    if await _need_owner(m, guard):
        return
    uid = _uid(command.args)
    if uid is None:
        await m.answer("/demote <code>user_id</code>")
        return
    ok, resp = await guard.demote_admin(uid, m.from_user.id, "Manual /demote")
    await m.answer(f"{ic('ok')} {uid}" if ok else
                   f"{ic('warn')} {t(L(m, guard), 'refused', r=html.escape(resp))}" + await _rights_warning(guard))


@router.message(Command("restrict", "unrestrict"))
async def restrict_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    if await _need_owner(m, guard):
        return
    lang = L(m, guard)
    uid = _uid(command.args)
    a = guard.store.admins.get(uid) if uid else None
    if a is None:
        await m.answer(f"/{command.command} <code>user_id</code>")
        return
    if command.command == "restrict":
        ok, resp = await guard.restrict_admin(a, m.from_user.id, "Manual /restrict")
        text = f"{ic('frozen')} {t(lang, 'admin.status_frozen')}"
    else:
        ok, resp = await guard.unrestrict_admin(a, m.from_user.id, "Manual /unrestrict")
        text = f"{ic('ok')} {_rights_text(a.rights, lang)}"
    await m.answer(text if ok else f"{text}\n{ic('warn')} {t(lang, 'refused', r=html.escape(resp))}")


@router.message(Command("setright"))
async def setright_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    if await _need_owner(m, guard):
        return
    lang = L(m, guard)
    parts = (command.args or "").split()
    if len(parts) != 3 or not parts[0].isdigit() or parts[1] not in TELEGRAM_RIGHTS or parts[2] not in ("on", "off"):
        await m.answer("/setright <code>user_id right on|off</code>\n\n" +
                       "\n".join(f"<code>{k}</code> {t(lang, 'r.' + k)}" for k in TELEGRAM_RIGHTS))
        return
    a = guard.store.admins.get(int(parts[0]))
    if a is None:
        await m.answer("/promote")
        return
    ok, resp = await panel.set_right(guard, a, parts[1], parts[2] == "on", m.from_user.id)
    await m.answer(_rights_text(a.rights, lang) + ("" if ok else f"\n{ic('warn')} {html.escape(resp)}"))


@router.message(Command("rights"))
async def rights_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    if await _need_owner(m, guard, channel=False):
        return
    uid = _uid(command.args)
    a = guard.store.admins.get(uid) if uid else None
    if a is None:
        await m.answer("/rights <code>user_id</code>")
        return
    lang = L(m, guard)
    await m.answer(panel.admin_detail_text(guard, a, lang), reply_markup=panel.admin_detail_kb(a, lang))


@router.message(Command("setsignature"))
async def setsignature_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    if await _need_owner(m, guard, channel=False):
        return
    parts = (command.args or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[0].isdigit():
        await m.answer("/setsignature <code>user_id signature</code>")
        return
    uid, sig = int(parts[0]), parts[1].strip()
    if uid not in guard.store.admins:
        await m.answer("/promote")
        return
    guard.store.set_signature(sig, uid)
    guard.store.audit(m.from_user.id, "set_signature", uid, None, sig)
    await m.answer(f"{ic('ok')} <b>{html.escape(sig)}</b> → <code>{uid}</code>")


# ------------------------------------------------------- primary owner
async def add_owner(m: Message, guard: Guard, uid: int) -> None:
    lang = L(m, guard)
    name = ""
    try:
        name = (await m.bot.get_chat(uid)).full_name or ""
    except Exception:  # noqa: BLE001 - only works if they started the bot; name is cosmetic
        pass
    guard.store.add_co_owner(uid, name, m.from_user.id)
    guard.store.audit(m.from_user.id, "add_owner", uid, True, name)
    await guard.notify_change(m.from_user.id, lambda lg: t(lg, "sens.owner_added", x=uid))
    await m.answer(panel.owners_text(guard, lang), reply_markup=panel.owners_kb(guard, lang))


@router.message(Command("addowner"))
async def addowner_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    if not guard.is_primary(m.from_user.id):
        await _deny(m, guard, "deny.primary")
        return
    uid = _uid(command.args)
    if uid is None or uid <= 0:
        await m.answer("/addowner <code>user_id</code>")
        return
    await add_owner(m, guard, uid)


@router.message(Command("delowner"))
async def delowner_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    if not guard.is_primary(m.from_user.id):
        await _deny(m, guard, "deny.primary")
        return
    uid = _uid(command.args)
    if uid is None or not guard.store.remove_co_owner(uid):
        await m.answer("/delowner <code>user_id</code>")
        return
    guard.store.audit(m.from_user.id, "remove_owner", uid, True)
    await m.answer(f"{ic('ok')} {t(L(m, guard), 'owners.removed')}")


@router.message(Command("cancel"))
async def cancel_cmd(m: Message, guard: Guard) -> None:
    await m.answer(t(L(m, guard), "nothing_cancel"))
