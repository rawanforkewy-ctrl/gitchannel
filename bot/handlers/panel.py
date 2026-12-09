"""Inline control panel (private chat). Navigation edits the panel message in
place; logs and stats are always sent as new messages so audit output is
never rewritten."""
from __future__ import annotations

import html
import time

from aiogram import Bot, F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.filters import CommandObject
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from ..constants import (DEFAULT_ALERT_TEMPLATE, ENGLISH_MODES, IMAGE_MODES, PROTECTION_FLAGS,
                         PUNISHMENT_MODES, TELEGRAM_RIGHTS)
from ..guard import Guard
from ..storage import Admin

router = Router(name="panel")
router.message.filter(F.chat.type == "private")

MAIN_TEXT = "🛡 <b>Control Panel</b>\nChoose a section:"
ON, OFF = "✅", "▫️"


class Input(StatesGroup):
    value = State()


# ------------------------------------------------------------------ keyboards
def _kb(rows: list[list[tuple[str, str]]], back: str | None = "p:main") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for row in rows:
        b.row(*(_btn(t, d) for t, d in row))
    nav = [_btn("⬅️ Back", back)] if back else []
    b.row(*nav, _btn("✖️ Close", "x"))
    return b.as_markup()


def _btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def main_kb() -> InlineKeyboardMarkup:
    return _kb([
        [("🛡 Protection", "p:prot"), ("🖼 Images", "p:img")],
        [("🛑 Forbidden words", "p:words"), ("🇬🇧 English", "p:en")],
        [("⚖️ Punishment", "p:pun"), ("🚨 Emergency", "p:em")],
        [("👮 Admins", "p:admins"), ("⚙️ Settings", "p:set")],
        [("📊 Stats", "lg:s"), ("📜 Logs", "lg:v")],
    ], back=None)


def _radio(options: dict, current: str, prefix: str) -> list[list[tuple[str, str]]]:
    return [[(f"{'🔘' if k == current else '⚪️'} {label}", f"{prefix}:{k}")] for k, label in options.items()]


def section(guard: Guard, name: str) -> tuple[str, InlineKeyboardMarkup]:
    s = guard.store.settings
    if name == "prot":
        flags = s["flags"]
        items = [(f"{ON if flags.get(k) else OFF} {label}", f"f:{k}") for k, label in PROTECTION_FLAGS.items()]
        return "🛡 <b>Protection</b>\nTap to toggle:", _kb([[i] for i in items])
    if name == "img":
        return "🖼 <b>Images</b>", _kb(_radio(IMAGE_MODES, s["image_mode"], "img"))
    if name == "en":
        rows = _radio(ENGLISH_MODES, s["english_mode"], "en")
        if s["english_mode"] == "selected_users":
            users = ", ".join(map(str, s["english_users"])) or "none"
            rows.append([(f"👥 Allowed: {users[:40]}", "in:english_users")])
        return "🇬🇧 <b>English protection</b>\nLatin letters (A-Z, including disguised ones) trigger it.", _kb(rows)
    if name == "pun":
        return ("⚖️ <b>Punishment for an identified admin</b>\nThe post is always deleted. Unsigned posts "
                "cannot be attributed, so they are only deleted.",
                _kb(_radio(PUNISHMENT_MODES, s["punishment_mode"], "pun")))
    if name == "em":
        n, t = s["emergency_counter"], s["emergency_trigger_count"]
        rows = [
            [(f"{'🔴 ON, tap to turn off' if s['emergency_mode'] else '🟢 OFF, tap to turn on'}", "em:toggle")],
            [(f"{ON if s['public_alerts'] else OFF} Also post alerts in the channel", "em:public")],
            [(f"⚡ Auto-trigger: {f'{n}/{t} violations' if t else 'disabled'}", "in:emergency_trigger_count")],
        ]
        return ("🚨 <b>Emergency mode</b>\nON strips every admin's real Telegram rights (they stay listed). "
                "OFF restores each admin's own saved rights exactly.", _kb(rows))
    if name == "words":
        rows = [
            [(f"{ON if s['forbidden_words_enabled'] else OFF} Protection enabled", "w:toggle")],
            [("📃 List / export", "w:export"), ("🔎 Search", "in:words_search")],
            [("➕ Add", "in:words_add"), ("➖ Remove", "in:words_remove")],
            [("📥 Import (text or .txt file)", "in:words_import")],
        ]
        return (f"🛑 <b>Forbidden words</b>: {len(guard.store.words)} words\n"
                "Whole-word, case-insensitive, ignores Arabic diacritics/tatweel and disguised letters.", _kb(rows))
    if name == "set":
        rows = [
            [(f"⏱ Flood limits: {_pairs(s['flood_thresholds'])}", "in:flood")],
            [(f"♻️ Duplicates: {s['duplicate_repeat']}× in {s['duplicate_window']}s", "in:duplicate")],
            [(f"@ Mentions limit: {s['mention_threshold']}", "in:mention_threshold"),
             (f"# Hashtags limit: {s['hashtag_threshold']}", "in:hashtag_threshold")],
            [(f"📣 Alert chat: {s['alert_chat_id'] or 'private DMs'}", "in:alert_chat")],
            [("📝 Alert template", "in:alert_template"), ("↩️ Reset template", "set:reset_tpl")],
        ]
        return "⚙️ <b>Settings</b>", _kb(rows)
    if name == "admins":
        return admins_text(guard), admins_kb(guard)
    return MAIN_TEXT, main_kb()


def _pairs(pairs: list) -> str:
    return ", ".join(f"{c}/{w}s" for c, w in pairs) or "off"


def admins_kb(guard: Guard) -> InlineKeyboardMarkup:
    rows = [[(f"{'🧊' if a.restricted else '👮'} {a.name or a.user_id}", f"a:{a.user_id}")]
            for a in guard.store.admins.values()]
    rows.append([("🔎 Manage admin by ID", "in:admin_id")])
    rows.append([("➕ Promote new admin", "in:promote")])
    return _kb(rows)


def admin_detail_kb(a: Admin) -> InlineKeyboardMarkup:
    rows = [[(f"{ON if a.rights.get(k) else OFF} {label}", f"ar:{a.user_id}:{k}")]
            for k, label in TELEGRAM_RIGHTS.items()]
    rows.append([(
        f"{'🚫' if a.protection_exempt else '🛡️'} All protections: {'bypassed' if a.protection_exempt else 'enabled'}",
        f"ab:{a.user_id}:prot",
    )])
    rows.append([("🧊 Freeze" if not a.restricted else "♻️ Restore", f"ax:{a.user_id}:frz"),
                 ("🗑 Demote", f"ax:{a.user_id}:dem")])
    rows.append([("✍️ Set signature", f"in:sig:{a.user_id}")])
    return _kb(rows, back="p:admins")


# ---------------------------------------------------------------------- texts
def admins_text(guard: Guard) -> str:
    if not guard.store.admins:
        return "👮 <b>Admins</b>\nNo admins yet. Promote one below or with /promote."
    sigs: dict[int, list[str]] = {}
    for sig, uid in guard.store.signatures.items():
        sigs.setdefault(uid, []).append(sig)
    lines = ["👮 <b>Admins</b> (🧊 = frozen)"]
    for a in guard.store.admins.values():
        sig = f" | signature: {html.escape(', '.join(sigs[a.user_id]))}" if a.user_id in sigs else ""
        lines.append(f"{'🧊' if a.restricted else '•'} <code>{a.user_id}</code> {html.escape(a.name)}{sig}")
    return "\n".join(lines)


def admin_detail_text(guard: Guard, a: Admin) -> str:
    sigs = [s for s, uid in guard.store.signatures.items() if uid == a.user_id]
    return (f"👮 <b>{html.escape(a.name or str(a.user_id))}</b> (<code>{a.user_id}</code>)\n"
            f"Status: {'🧊 FROZEN (rights suspended, restored on unfreeze)' if a.restricted else 'active'}\n"
            f"Signatures: {html.escape(', '.join(sigs)) or 'none'}\n"
            "Tap a right to toggle it (applied on Telegram immediately unless frozen):")


def stats_text(guard: Guard) -> str:
    st = guard.store.stats
    top = guard.store.top_offender()
    lines = [
        "📊 <b>Statistics</b>",
        f"Deleted posts: <b>{st.get('deleted', 0)}</b>",
        f"• links/phones: {st.get('links', 0)}",
        f"• forbidden words: {st.get('words', 0)}",
        f"• English: {st.get('english', 0)}",
        f"• media: {st.get('media', 0)}",
        f"• flood/duplicates: {st.get('flood', 0)}",
        f"• edits blocked: {st.get('edits_blocked', 0)}",
        f"Emergencies: {st.get('emergencies', 0)}",
    ]
    if top:
        lines.append(f"Top offender: {html.escape(str(top[0]))} ({top[1]})")
    return "\n".join(lines)


def _when(ts: float) -> str:
    return time.strftime("%m-%d %H:%M", time.localtime(ts))


def violations_text(guard: Guard) -> str:
    rows = guard.store.recent("violations")
    if not rows:
        return "📜 No violations yet."
    out = ["📜 <b>Recent violations</b>"]
    for _id, ts, _uid, author, violation, _content, action in rows:
        out.append(f"<code>{_when(ts)}</code> {html.escape(author or '?')}: <b>{html.escape(violation)}</b> → "
                   f"{html.escape(action)}")
    return "\n".join(out)[:4096]


def audit_text(guard: Guard) -> str:
    rows = guard.store.recent("audit")
    if not rows:
        return "🧾 No admin actions yet."
    out = ["🧾 <b>Audit log</b>"]
    for _id, ts, actor, action, target, ok, details in rows:
        mark = "" if ok is None else (" ✅" if ok else " ❌")
        who = "auto" if not actor else actor
        tgt = f" → <code>{target}</code>" if target else ""
        out.append(f"<code>{_when(ts)}</code> [{who}] {html.escape(action)}{tgt}{mark} {html.escape(details or '')[:120]}")
    return "\n".join(out)[:4096]


def emergency_report(on: bool, results: list[tuple[int, bool, str]]) -> str:
    head = "🔴 Emergency mode ON." if on else "🟢 Emergency mode OFF."
    if not results:
        return head + " No admins needed changes."
    lines = [head, "Frozen:" if on else "Restored:"]
    for uid, ok, resp in results:
        lines.append(f"{'✅' if ok else '❌'} <code>{uid}</code>" + ("" if ok else f" ({html.escape(resp)})"))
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


# ------------------------------------------------------------------ callbacks
OWNER_PREFIXES = ("a:", "ar:", "ax:", "ab:", "em:toggle", "in:promote", "in:sig:", "in:admin_id")


async def _show(cq: CallbackQuery, text: str, kb: InlineKeyboardMarkup) -> None:
    try:
        await cq.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest as e:
        if "not modified" not in e.message:
            raise


@router.callback_query()
async def on_callback(cq: CallbackQuery, guard: Guard, state: FSMContext, bot: Bot) -> None:
    data, uid = cq.data or "", cq.from_user.id
    if not guard.is_staff(uid) or not guard.channel_ids:
        await cq.answer("⛔ Not allowed.", show_alert=True)
        return
    if data.startswith(OWNER_PREFIXES) and not guard.is_owner(uid):
        await cq.answer("⛔ Owner only.", show_alert=True)
        return
    st, s = guard.store, guard.store.settings
    kind, _, arg = data.partition(":")

    if data == "x":
        await cq.message.delete()
    elif kind == "p":
        await _show(cq, *section(guard, arg))
    elif kind == "f" and arg in PROTECTION_FLAGS:
        new = st.toggle_flag(arg)
        st.audit(uid, "flag", None, None, f"{arg}={new}")
        await _show(cq, *section(guard, "prot"))
    elif kind in ("img", "en", "pun"):
        options, key, sec = {"img": (IMAGE_MODES, "image_mode", "img"), "en": (ENGLISH_MODES, "english_mode", "en"),
                             "pun": (PUNISHMENT_MODES, "punishment_mode", "pun")}[kind]
        if arg in options:
            st.set(key, arg)
            st.audit(uid, key, None, None, arg)
        await _show(cq, *section(guard, sec))
    elif data == "em:toggle":
        on = not s["emergency_mode"]
        await cq.answer("Working…")
        results = await guard.set_emergency(on, uid, "Panel toggle")
        await cq.message.answer(emergency_report(on, results))
        await _show(cq, *section(guard, "em"))
        return
    elif data == "em:public":
        st.set("public_alerts", not s["public_alerts"])
        await _show(cq, *section(guard, "em"))
    elif data == "w:toggle":
        st.set("forbidden_words_enabled", not s["forbidden_words_enabled"])
        st.audit(uid, "forbidden_words", None, None, str(s["forbidden_words_enabled"]))
        await _show(cq, *section(guard, "words"))
    elif data == "w:export":
        if not st.words:
            await cq.answer("The list is empty.", show_alert=True)
            return
        await cq.message.answer_document(
            BufferedInputFile("\n".join(st.words).encode(), "forbidden_words.txt"),
            caption=f"🛑 {len(st.words)} forbidden words",
        )
    elif data == "set:reset_tpl":
        st.set("alert_template", DEFAULT_ALERT_TEMPLATE)
        await cq.answer("Template reset.")
        return
    elif kind == "lg":
        text = {"s": stats_text, "v": violations_text}[arg](guard)
        await cq.message.answer(text)
        if arg == "v":
            await cq.message.answer(audit_text(guard))
    elif kind == "a":
        a = st.admins.get(int(arg))
        if a:
            await _show(cq, admin_detail_text(guard, a), admin_detail_kb(a))
    elif kind == "ar":
        a_id, _, right = arg.partition(":")
        a = st.admins.get(int(a_id))
        if a and right in TELEGRAM_RIGHTS:
            ok, resp = await set_right(guard, a, right, not a.rights.get(right), uid)
            if not ok:
                await cq.answer(f"Telegram refused: {resp}"[:200], show_alert=True)
            await _show(cq, admin_detail_text(guard, a), admin_detail_kb(a))
    elif kind == "ab":
        a_id, _, setting = arg.partition(":")
        a = st.admins.get(int(a_id))
        if a and setting == "prot":
            a.protection_exempt = not a.protection_exempt
            st.save_admin(a)
            st.audit(uid, "admin_protection_exemption", a.user_id, None, str(a.protection_exempt))
            await _show(cq, admin_detail_text(guard, a), admin_detail_kb(a))
    elif kind == "ax":
        a_id, _, act = arg.partition(":")
        a = st.admins.get(int(a_id))
        if a and act == "frz":
            fn = guard.unrestrict_admin if a.restricted else guard.restrict_admin
            ok, resp = await fn(a, uid, "Panel")
            if not ok:
                await cq.answer(f"Telegram refused: {resp}"[:200], show_alert=True)
            await _show(cq, admin_detail_text(guard, a), admin_detail_kb(a))
        elif a and act == "dem":
            ok, resp = await guard.demote_admin(a.user_id, uid, "Panel")
            if not ok:
                await cq.answer(f"Removed from bot; Telegram refused: {resp}"[:200], show_alert=True)
            await _show(cq, *section(guard, "admins"))
    elif kind == "in":
        await state.set_state(Input.value)
        await state.update_data(field=arg, panel_id=cq.message.message_id)
        await cq.message.answer(PROMPTS.get(arg.split(":")[0], "Send the value.") + "\n\n/cancel to abort.")
    await cq.answer()


# --------------------------------------------------------------- text inputs
PROMPTS = {
    "words_add": "Send words to add: one per line or comma-separated.",
    "words_remove": "Send words to remove: one per line or comma-separated.",
    "words_search": "Send a search term.",
    "words_import": "Paste the list (one per line / comma-separated) or send a .txt file.",
    "english_users": "Send user IDs allowed to write English (comma-separated), or <code>clear</code>.",
    "emergency_trigger_count": "Violations that auto-enable emergency mode (0 = never):",
    "flood": "Flood limits as count:seconds pairs, e.g. <code>5:5,8:10,12:20</code> (or <code>off</code>).",
    "duplicate": "Duplicates as repeats:seconds, e.g. <code>3:60</code>.",
    "mention_threshold": "Mentions per post that count as spam:",
    "hashtag_threshold": "Hashtags per post that count as spam:",
    "alert_chat": "Chat ID to post alerts in (negative number), or <code>off</code> for private DMs only.",
    "alert_template": ("Send the new alert template. Placeholders:\n<code>{violation} {name} {user_id} {link} "
                       "{time} {punishment} {original}</code>"),
    "promote": "Send the user ID to promote (they must be subscribed to the channel).",
    "admin_id": "Send the registered admin's user ID to manage permissions or exempt them from all protections.",
    "sig": "Send the exact signature text shown under this admin's posts.",
}


def _split(text: str) -> list[str]:
    return [w.strip() for line in text.splitlines() for w in line.split(",") if w.strip()]


@router.message(StateFilter(Input.value), Command("cancel"))
async def cancel_input(m: Message, state: FSMContext) -> None:
    await state.clear()
    await m.answer("Cancelled.")


@router.message(StateFilter(Input.value))
async def on_input(m: Message, state: FSMContext, guard: Guard, bot: Bot) -> None:
    data = await state.get_data()
    await state.clear()
    if (m.text or "").startswith("/"):
        raise SkipHandler  # another command: abandon the prompt and run it
    field, uid = data.get("field", ""), m.from_user.id
    if not guard.is_staff(uid):
        return
    st, s = guard.store, guard.store.settings
    text = (m.text or m.caption or "").strip()
    if m.document and field in ("words_import", "words_add"):
        if (m.document.file_size or 0) > 2_000_000:
            await m.answer("File too large (max 2 MB).")
            return
        buf = await bot.download(m.document)
        text = buf.read().decode("utf-8", "ignore")
    reply = "❌ Invalid value, nothing changed."

    def num() -> int | None:
        return int(text) if text.isdigit() else None

    if field in ("words_add", "words_import"):
        words = _split(text)
        added = st.add_words(words, uid)
        reply = f"✅ Added {added} (skipped {len(words) - added} duplicates). Total: {len(st.words)}."
    elif field == "words_remove":
        reply = f"✅ Removed {st.remove_words(_split(text))}. Total: {len(st.words)}."
    elif field == "words_search":
        q = text.lower()
        hits = [w for w in st.words if q in w]
        reply = (f"🔎 {len(hits)} match(es):\n" + "\n".join(html.escape(w) for w in hits[:200])) if hits else "No matches."
    elif field == "english_users":
        ids = [] if text.lower() == "clear" else [int(x) for x in _split(text) if x.lstrip("-").isdigit()]
        st.set("english_users", ids)
        reply = f"✅ Allowed users: {ids or 'none'}"
    elif field == "admin_id" and guard.is_owner(uid) and text.isdigit():
        a = st.admins.get(int(text))
        if a:
            await m.answer(admin_detail_text(guard, a), reply_markup=admin_detail_kb(a))
            return
        reply = "❌ No registered admin found with that ID."
    elif field == "emergency_trigger_count" and num() is not None:
        st.set("emergency_trigger_count", num())
        st.set("emergency_counter", 0)
        reply = "✅ Saved."
    elif field in ("mention_threshold", "hashtag_threshold") and num():
        st.set(field, num())
        reply = "✅ Saved."
    elif field == "flood":
        if text.lower() == "off":
            if s["flags"]["anti_flood"]:
                st.toggle_flag("anti_flood")
            reply = "✅ Flood detection off."
        else:
            pairs = [p.split(":") for p in text.replace(" ", "").split(",")]
            if pairs and all(len(p) == 2 and p[0].isdigit() and p[1].isdigit() and int(p[0]) > 1 for p in pairs):
                st.set("flood_thresholds", [[int(c), int(w)] for c, w in pairs])
                reply = "✅ Saved."
    elif field == "duplicate":
        p = text.replace(" ", "").split(":")
        if len(p) == 2 and p[0].isdigit() and p[1].isdigit() and int(p[0]) > 1:
            st.set("duplicate_repeat", int(p[0]))
            st.set("duplicate_window", int(p[1]))
            reply = "✅ Saved."
    elif field == "alert_chat":
        if text.lower() == "off":
            st.set("alert_chat_id", None)
            reply = "✅ Alerts go to private DMs only."
        elif text.lstrip("-").isdigit():
            st.set("alert_chat_id", int(text))
            reply = "✅ Saved."
    elif field == "alert_template" and text:
        st.set("alert_template", text)
        reply = "✅ Template saved."
    elif field == "promote" and guard.is_owner(uid) and text.isdigit():
        from .commands import promote_cmd  # one code path for promotion

        await promote_cmd(m, CommandObject(command="promote", args=text), guard)
        return
    elif field.startswith("sig:") and guard.is_owner(uid) and text:
        target = int(field.split(":")[1])
        if target in st.admins:
            st.set_signature(text, target)
            st.audit(uid, "set_signature", target, None, text)
            reply = f"✅ Posts signed <b>{html.escape(text)}</b> now belong to <code>{target}</code>."
    if reply.startswith("✅"):
        st.audit(uid, f"setting:{field}", None, None, text[:200])
    await m.answer(reply[:4096])
