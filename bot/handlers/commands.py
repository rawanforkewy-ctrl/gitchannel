"""Private-chat commands. Channel posts carry no sender, so every management
action happens here, in a DM with the bot, and targets the protected channel."""
from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import Message

from ..constants import DEFAULT_RIGHTS, TELEGRAM_RIGHTS
from ..guard import Guard
from ..storage import Admin
from . import panel

router = Router(name="commands")
router.message.filter(F.chat.type == "private")

HELP = """<b>Channel Guard</b>, protection for one Telegram channel.
Everything is managed here, in this private chat.

<b>General</b>
/panel: control panel (all settings)
/stats: statistics
/logs: recent violations and audit log
/check: verify the bot's own rights in the channel

<b>Owner only</b>
/emergency: toggle emergency mode
/promote <code>user_id</code>: make someone a channel admin (posting only)
/demote <code>user_id</code>: remove an admin completely (Telegram + bot)
/restrict <code>user_id</code> / /unrestrict <code>user_id</code>: freeze/restore an admin's rights
/setright <code>user_id right on|off</code>: change one right (or use /panel, Admins)
/rights <code>user_id</code>: show an admin's rights
/setsignature <code>user_id signature</code>: map a post signature to an admin (or owner)
/admins: list admins

<b>Notes</b>
• The bot can only change rights of admins it promoted itself.
• Admins are not exempt from rules; only owners are.
• Open a chat with the bot once (/start) to receive private alerts."""


def _uid(arg: str | None) -> int | None:
    first = (arg or "").split(maxsplit=1)[0] if arg else ""
    return int(first) if first.lstrip("-").isdigit() else None


def _rights_text(rights: dict) -> str:
    on = [label for k, label in TELEGRAM_RIGHTS.items() if rights.get(k)]
    return ", ".join(on) or "none"


async def _need_channel(m: Message, guard: Guard) -> bool:
    if not guard.channel_ids:
        await m.answer("No protected channels yet. Add me to a channel as an administrator.")
        return True
    return False


async def _need_owner(m: Message, guard: Guard) -> bool:
    if not guard.is_owner(m.from_user.id):
        await m.answer("⛔ Owner only.")
        return True
    return await _need_channel(m, guard)


async def _need_staff(m: Message, guard: Guard) -> bool:
    if not guard.is_staff(m.from_user.id):
        await m.answer("⛔ Admins and owner only.")
        return True
    return await _need_channel(m, guard)


async def _rights_warning(guard: Guard) -> str:
    missing_by_channel = []
    for channel_id in guard.channel_ids:
        missing = [right for right, ok in (await guard.bot_rights(channel_id, force=True)).items() if not ok]
        if missing:
            missing_by_channel.append(f"<code>{channel_id}</code>: {', '.join(missing)}")
    if not missing_by_channel:
        return ""
    return ("\n\n⚠️ The bot itself is missing rights:\n" + "\n".join(missing_by_channel) + ". "
            "Give it these rights in Channel → Administrators, or nothing can be enforced on Telegram.")


@router.message(CommandStart())
async def start(m: Message) -> None:
    await m.answer("👋 Channel Guard is running.\nAlerts will reach you here. Use /help to see the commands.")


@router.message(Command("help"))
async def help_(m: Message) -> None:
    await m.answer(HELP)


@router.message(Command("panel", "settings"))
async def panel_cmd(m: Message, guard: Guard) -> None:
    if await _need_staff(m, guard):
        return
    await m.answer(panel.MAIN_TEXT, reply_markup=panel.main_kb())


@router.message(Command("stats"))
async def stats_cmd(m: Message, guard: Guard) -> None:
    if not await _need_staff(m, guard):
        await m.answer(panel.stats_text(guard))


@router.message(Command("logs"))
async def logs_cmd(m: Message, guard: Guard) -> None:
    if not await _need_staff(m, guard):
        await m.answer(panel.violations_text(guard))
        await m.answer(panel.audit_text(guard))


@router.message(Command("check"))
async def check_cmd(m: Message, guard: Guard) -> None:
    if await _need_staff(m, guard):
        return
    channel_lines = []
    for channel_id in guard.channel_ids:
        rights = await guard.bot_rights(channel_id, force=True)
        lines = [f"{'✅' if ok else '❌'} <code>{right}</code>" for right, ok in rights.items()]
        channel_lines.append(f"<b>Channel <code>{channel_id}</code></b>\n" + "\n".join(lines))
    mode = "webhook" if guard.cfg.use_webhook else "polling"
    await m.answer(
        "\n\n".join(channel_lines)
        + f"\n\nMode: {mode} | admins: {len(guard.store.admins)} | words: {len(guard.store.words)}"
    )


@router.message(Command("emergency"))
async def emergency_cmd(m: Message, guard: Guard) -> None:
    if await _need_owner(m, guard):
        return
    on = not guard.store.settings["emergency_mode"]
    results = await guard.set_emergency(on, m.from_user.id, "Manual /emergency")
    await m.answer(panel.emergency_report(on, results) + await _rights_warning(guard))


@router.message(Command("admins"))
async def admins_cmd(m: Message, guard: Guard) -> None:
    if not await _need_staff(m, guard):
        await m.answer(panel.admins_text(guard), reply_markup=panel.admins_kb(guard))


@router.message(Command("promote"))
async def promote_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    if await _need_owner(m, guard):
        return
    uid = _uid(command.args)
    if uid is None:
        await m.answer("Usage: /promote <code>user_id</code>")
        return
    if guard.is_owner(uid):
        await m.answer("That is an owner.")
        return
    name = ""
    try:
        member = await m.bot.get_chat_member(guard.channel_id, uid)
        name = member.user.full_name
    except Exception:  # noqa: BLE001 - name is cosmetic
        pass
    existing = guard.store.admins.get(uid)
    a = existing or Admin(uid, name, dict(DEFAULT_RIGHTS), False, m.from_user.id, m.date.timestamp())
    a.name = name or a.name
    a.restricted = False
    guard.store.save_admin(a)
    ok, resp = await guard.apply_rights(uid, a.rights)
    guard.store.audit(m.from_user.id, "promote", uid, ok, resp)
    who = html.escape(a.name or str(uid))
    if ok:
        await m.answer(f"✅ <b>{who}</b> is now an admin with: {_rights_text(a.rights)}.\nChange rights in /panel → Admins.")
    else:
        await m.answer(f"⚠️ Saved in the bot, but Telegram refused: <code>{html.escape(resp)}</code>\n"
                       "The user must be subscribed to the channel." + await _rights_warning(guard))


@router.message(Command("demote"))
async def demote_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    if await _need_owner(m, guard):
        return
    uid = _uid(command.args)
    if uid is None:
        await m.answer("Usage: /demote <code>user_id</code>")
        return
    ok, resp = await guard.demote_admin(uid, m.from_user.id, "Manual /demote")
    await m.answer("✅ Demoted on Telegram and removed from the bot." if ok else
                   f"Removed from the bot. Telegram refused: <code>{html.escape(resp)}</code>"
                   + await _rights_warning(guard))


@router.message(Command("restrict", "unrestrict"))
async def restrict_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    if await _need_owner(m, guard):
        return
    uid = _uid(command.args)
    a = guard.store.admins.get(uid) if uid else None
    if a is None:
        await m.answer(f"Usage: /{command.command} <code>user_id</code> (must be a registered admin)")
        return
    if command.command == "restrict":
        ok, resp = await guard.restrict_admin(a, m.from_user.id, "Manual /restrict")
        text = "🧊 Rights frozen (still listed as admin)."
    else:
        ok, resp = await guard.unrestrict_admin(a, m.from_user.id, "Manual /unrestrict")
        text = f"✅ Restored: {_rights_text(a.rights)}."
    await m.answer(text if ok else f"{text}\n⚠️ Telegram refused: <code>{html.escape(resp)}</code>")


@router.message(Command("setright"))
async def setright_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    if await _need_owner(m, guard):
        return
    parts = (command.args or "").split()
    keys = "\n".join(f"<code>{k}</code>: {v}" for k, v in TELEGRAM_RIGHTS.items())
    if len(parts) != 3 or not parts[0].isdigit() or parts[1] not in TELEGRAM_RIGHTS or parts[2] not in ("on", "off"):
        await m.answer("Usage: /setright <code>user_id right on|off</code>\n\n" + keys)
        return
    a = guard.store.admins.get(int(parts[0]))
    if a is None:
        await m.answer("Not a registered admin. /promote first.")
        return
    ok, resp = await panel.set_right(guard, a, parts[1], parts[2] == "on", m.from_user.id)
    await m.answer(f"Rights: {_rights_text(a.rights)}" + ("" if ok else f"\n⚠️ {html.escape(resp)}"))


@router.message(Command("rights"))
async def rights_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    if await _need_staff(m, guard):
        return
    uid = _uid(command.args)
    a = guard.store.admins.get(uid) if uid else None
    if a is None:
        await m.answer("Usage: /rights <code>user_id</code> (registered admin)")
        return
    await m.answer(panel.admin_detail_text(guard, a))


@router.message(Command("setsignature"))
async def setsignature_cmd(m: Message, command: CommandObject, guard: Guard) -> None:
    if await _need_owner(m, guard):
        return
    parts = (command.args or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[0].lstrip("-").isdigit():
        await m.answer("Usage: /setsignature <code>user_id signature text</code>\n"
                       "Use the exact name shown under that admin's posts. Works for owners too, "
                       "so your own signed posts are recognised as yours.")
        return
    uid, sig = int(parts[0]), parts[1].strip()
    if uid not in guard.store.admins and not guard.is_owner(uid):
        await m.answer("That user is not an admin or owner. /promote first.")
        return
    guard.store.set_signature(sig, uid)
    guard.store.audit(m.from_user.id, "set_signature", uid, None, sig)
    await m.answer(f"✅ Posts signed <b>{html.escape(sig)}</b> now belong to <code>{uid}</code>.")


@router.message(Command("cancel"))
async def cancel_cmd(m: Message) -> None:
    await m.answer("Nothing to cancel.")
