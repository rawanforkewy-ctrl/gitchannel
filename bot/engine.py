"""Rule evaluation: given a channel post and who posted it, decide whether it
breaks a rule. Pure in-memory work (no awaits except the admin-list lookup
used to resolve signatures), so a clean post is handled in microseconds.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

from aiogram.types import InlineKeyboardMarkup, Message, MessageEntity

from . import detectors as d
from .storage import Store


@dataclass(slots=True, frozen=True)
class Actor:
    kind: str  # "owner" | "admin" | "unknown_signed" | "anonymous"
    user_id: int | None = None
    name: str = ""

    @property
    def is_active_admin(self) -> bool:
        return self.kind == "admin"


@dataclass(slots=True, frozen=True)
class Verdict:
    violation: str
    stat: str = "deleted"
    burst: tuple[int, ...] = ()  # extra message ids to delete (flood)


_LINK_ENTITIES = frozenset({"url", "text_link", "email"})


def media_signature(m: Message) -> str | None:
    for attr in ("photo", "video", "animation", "document", "audio", "voice", "video_note", "sticker"):
        obj = getattr(m, attr)
        if obj:
            if attr == "photo":
                obj = obj[-1]
            return f"{attr}:{obj.file_unique_id}"
    return None


def _entities(m: Message) -> list[MessageEntity]:
    return (m.entities or []) + (m.caption_entities or [])


def _has_link_markup(m: Message) -> bool:
    for e in _entities(m):
        if e.type in _LINK_ENTITIES:
            return True
    kb = m.reply_markup
    if isinstance(kb, InlineKeyboardMarkup):
        for row in kb.inline_keyboard:
            for b in row:
                if b.url or b.login_url or b.web_app:
                    return True
    return False


def _is_empty(m: Message) -> bool:
    if (m.text or m.caption or "").strip():
        return False
    return not any(
        getattr(m, a)
        for a in ("photo", "video", "animation", "document", "audio", "voice", "video_note", "sticker",
                  "poll", "game", "contact", "location", "venue", "dice", "story", "paid_media", "giveaway")
    )


def _protection_exempt(actor: Actor, store: Store) -> bool:
    if actor.kind != "admin" or actor.user_id is None:
        return False
    admin = store.admins.get(actor.user_id)
    return bool(admin and admin.protection_exempt)


def evaluate(m: Message, actor: Actor, store: Store, rates: d.RateTracker | None) -> Verdict | None:
    """rates=None skips flood/duplicate tracking (used when re-checking edits)."""
    if _protection_exempt(actor, store):
        return None

    s = store.settings
    f = s["flags"]
    admin = actor.is_active_admin

    if f.get("block_channel_posts") and not m.author_signature:
        return Verdict("Unsigned post sent as channel")

    if f["block_empty"] and _is_empty(m):
        return Verdict("Empty message")

    # ---- media types
    if m.photo:
        mode = s["image_mode"]
        if mode == "block_all" or (mode == "admins_only" and not admin):
            return Verdict("Image", "media")
    media_rules = (
        ("block_gif", "animation", "GIF"),
        ("block_stickers", "sticker", "Sticker"),
        ("block_video_note", "video_note", "Video note"),
        ("block_voice", "voice", "Voice message"),
        ("block_video", "video", "Video"),
        ("block_audio", "audio", "Audio file"),
        ("block_document", "document", "File"),
        ("block_poll", "poll", "Poll"),
        ("block_game", "game", "Game"),
        ("block_contact", "contact", "Contact"),
    )
    for flag, attr, label in media_rules:
        if f.get(flag) and getattr(m, attr):
            # aiogram exposes GIFs as both .animation and .document
            if attr == "document" and m.animation:
                continue
            return Verdict(label, "media")
    if f.get("block_location") and (m.location or m.venue):
        return Verdict("Location", "media")
    if f.get("block_forwards") and m.forward_origin:
        return Verdict("Forwarded post", "media")

    # ---- text rules (normalize once)
    raw = m.text or m.caption or ""
    text = d.normalize(raw) if raw else ""

    if f["block_links"] and not (f.get("links_admins_only") and admin):
        if _has_link_markup(m) or d.contains_link(text):
            return Verdict("Link", "links")

    if text:
        if f.get("block_phone_numbers") and d.contains_phone(text):
            return Verdict("Phone number", "links")

        if f.get("anti_kasra") and d.contains_kasra(raw):
            return Verdict("Kasra evasion", "words")

        if s["forbidden_words_enabled"] and len(store.matcher):
            hit = store.matcher.find(d.normalize_words(raw))
            if hit:
                return Verdict(f"Forbidden word ({hit})", "words")

        mode = s["english_mode"]
        if mode != "disabled" and d.contains_english(text):
            exempt = (mode == "admins_only" and admin) or (
                mode == "selected_users" and actor.user_id in s["english_users"]
            )
            if not exempt:
                return Verdict("English text", "english")

        if f.get("anti_mass_mention") and d.count_mentions(text) >= s["mention_threshold"]:
            return Verdict("Mass mention")
        if f.get("anti_spam_hashtags") and d.count_hashtags(text) >= s["hashtag_threshold"]:
            return Verdict("Spammy hashtags")

    # ---- behaviour rules. With no signature every post comes from "the
    # channel", so these are tracked per signature (or channel-wide).
    if rates is None:
        return None
    author = (m.chat.id, actor.user_id or (m.author_signature and d.normalize(m.author_signature)) or "channel")
    if f["anti_duplicate"]:
        sig = media_signature(m) or (hashlib.blake2b(text.strip().encode(), digest_size=12).hexdigest()
                                     if text.strip() else None)
        if sig and rates.duplicate(author, sig, s["duplicate_window"], s["duplicate_repeat"]):
            return Verdict("Duplicate content", "flood")
    if f["anti_flood"]:
        burst = rates.flood(author, m.message_id, s["flood_thresholds"])
        if burst:
            return Verdict("Flood (too many posts)", "flood", tuple(i for i in burst if i != m.message_id))
    return None


def evaluate_edit(m: Message, actor: Actor, store: Store) -> Verdict | None:
    if _protection_exempt(actor, store):
        return None

    f = store.settings["flags"]
    new_media = media_signature(m)
    old = store.recent_posts.get((m.chat.id, m.message_id))
    if new_media:
        replaced = old is None or old[1] != new_media
        if replaced and f["block_edited_media"]:
            return Verdict("Edited/replaced media", "edits_blocked")
        if not replaced and f["block_edited_text"]:
            return Verdict("Edited caption", "edits_blocked")
    elif f["block_edited_text"]:
        return Verdict("Edited text", "edits_blocked")
    return None
