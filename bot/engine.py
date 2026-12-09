"""Rule evaluation: given a channel post and who posted it, decide whether it
breaks a rule. Pure in-memory work, so a clean post is handled in
microseconds. Rules are checked cheapest-first.
"""
from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass
from functools import lru_cache

from aiogram.types import InlineKeyboardMarkup, Message, MessageEntity

from . import detectors as d
from .constants import CONTENT_ATTRS, MEDIA_RULES, SERVICE_ATTRS
from .i18n import t
from .storage import Store


@dataclass(slots=True, frozen=True)
class Actor:
    kind: str  # "admin" | "restricted_admin" | "unknown_signed" | "anonymous"
    user_id: int | None = None
    name: str = ""
    verified: bool = False  # live admin list confirms exactly this admin carries the signature
    spoof: bool = False  # the signature matches more than one admin

    @property
    def is_active_admin(self) -> bool:
        return self.kind == "admin"


@dataclass(slots=True, frozen=True)
class Verdict:
    code: str  # i18n key, e.g. "v.link" or "f.block_gif"
    stat: str = "deleted"
    burst: tuple[int, ...] = ()  # extra message ids to delete (flood)
    detail: str = ""
    critical: bool = False  # raid post: emergency immediately

    def label(self, lang: str) -> str:
        return t(lang, self.code) + (f" ({self.detail})" if self.detail else "")


_LINK_ENTITIES = frozenset({"url", "text_link", "email"})
_QUOTE_ENTITIES = frozenset({"blockquote", "expandable_blockquote"})


def media_signature(m: Message) -> str | None:
    for attr in ("photo", "video", "animation", "document", "audio", "voice", "video_note", "sticker", "live_photo"):
        obj = getattr(m, attr, None)
        if obj:
            if attr == "photo":
                obj = obj[-1]
            uid = getattr(obj, "file_unique_id", None)
            return f"{attr}:{uid}" if uid else attr
    return None


def is_service(m: Message) -> bool:
    return any(getattr(m, a, None) for a in SERVICE_ATTRS)


def _entities(m: Message) -> list[MessageEntity]:
    return (m.entities or []) + (m.caption_entities or [])


def _buttons(m: Message):
    kb = m.reply_markup
    if isinstance(kb, InlineKeyboardMarkup):
        for row in kb.inline_keyboard:
            yield from row


@lru_cache(maxsize=8)
def _whitelist(domains: tuple[str, ...]) -> re.Pattern | None:
    if not domains:
        return None
    alts = "|".join(re.escape(x.lower().strip().strip("/")) for x in sorted(domains, key=len, reverse=True) if x.strip())
    return re.compile(r"(?:[a-z][a-z0-9+.-]*://)?(?:[\w-]+\.)*(?:" + alts + r")(?:[/?#][^\s]*)?")


def _url_ok(url: str, wl: re.Pattern | None) -> bool:
    if wl is None:
        return False
    rest = wl.sub(" ", d.normalize(url))
    return not d.contains_link(rest) and rest.strip() == ""


def _link_violation(m: Message, text: str, wl: re.Pattern | None) -> bool:
    for e in _entities(m):
        if e.type == "text_link" and not _url_ok(e.url or "", wl):
            return True
        if e.type == "email" and wl is None:
            return True
    for b in _buttons(m):
        if b.url and not _url_ok(b.url, wl):
            return True
        if b.login_url or b.web_app:
            return True
    if wl is not None:
        text = wl.sub(" ", text)
    return d.contains_link(text)


def _is_empty(m: Message) -> bool:
    if (m.text or m.caption or "").strip():
        return False
    return not any(getattr(m, a, None) for a in CONTENT_ATTRS)


def _in_quiet_hours(window: list | None, offset: float) -> bool:
    if not window:
        return False
    start, end = window
    hour = time.gmtime(time.time() + offset * 3600).tm_hour
    return start <= hour < end if start < end else (hour >= start or hour < end)


def _exempt(actor: Actor, store: Store) -> bool:
    """Full exemption only for an admin whose identity the live admin list
    confirmed: a signature alone is just a name anyone can copy."""
    if actor.kind != "admin" or actor.user_id is None or not actor.verified:
        return False
    a = store.admins.get(actor.user_id)
    return bool(a and a.protection_exempt)


def evaluate(m: Message, actor: Actor, store: Store, rates: d.RateTracker | None) -> Verdict | None:
    """rates=None skips flood/duplicate tracking (edits and /test)."""
    if _exempt(actor, store):
        return None
    s = store.settings
    f = s["flags"]
    admin = actor.is_active_admin

    if _in_quiet_hours(s["quiet_hours"], s["utc_offset"]):
        return Verdict("v.quiet")
    if f["block_channel_posts"] and not m.author_signature:
        return Verdict("v.unsigned")
    if f["block_empty"] and _is_empty(m):
        return Verdict("v.empty")

    # ---- media types
    if m.photo:
        mode = s["image_mode"]
        if mode == "block_all" or (mode == "admins_only" and not admin):
            return Verdict("v.image", "media")
    for flag, attrs in MEDIA_RULES:
        if f[flag] and any(getattr(m, a, None) for a in attrs):
            if flag == "block_document" and m.animation:  # GIFs also appear as documents
                continue
            return Verdict(f"f.{flag}", "media")

    if f["block_text"] and m.text and not any(getattr(m, a, None) for a in CONTENT_ATTRS):
        return Verdict("f.block_text", "media")

    # ---- quotes, replies, forwards
    if f["block_media_quote"]:
        for ref in (m.external_reply, m.reply_to_message):
            if ref is not None and any(getattr(ref, a, None) for a in CONTENT_ATTRS):
                return Verdict("f.block_media_quote", "quotes")
    if f["block_story_reply"] and (m.reply_to_story or (m.external_reply and m.external_reply.story)):
        return Verdict("f.block_story_reply", "quotes")
    if f["block_forwards"] and m.forward_origin:
        return Verdict("f.block_forwards", "quotes")
    if f["block_external_reply"] and m.external_reply:
        return Verdict("f.block_external_reply", "quotes")
    if f["block_quote_reply"] and m.quote:
        return Verdict("f.block_quote_reply", "quotes")
    if f["block_replies"] and (m.reply_to_message or m.reply_to_story or m.external_reply):
        return Verdict("f.block_replies", "quotes")
    ents = _entities(m)
    if f["block_blockquote"] and any(e.type in _QUOTE_ENTITIES for e in ents):
        return Verdict("f.block_blockquote", "quotes")

    # ---- formatting & extras
    if f["block_spoiler"] and (m.has_media_spoiler or any(e.type == "spoiler" for e in ents)):
        return Verdict("f.block_spoiler", "media")
    if f["block_custom_emoji"] and any(e.type == "custom_emoji" for e in ents):
        return Verdict("f.block_custom_emoji", "media")
    if f["block_buttons"] and isinstance(m.reply_markup, InlineKeyboardMarkup):
        return Verdict("f.block_buttons", "links")
    if f["block_inline_bots"] and m.via_bot:
        return Verdict("f.block_inline_bots", "media")
    if f["block_link_preview"] and m.link_preview_options and not m.link_preview_options.is_disabled \
            and m.link_preview_options.url:
        return Verdict("f.block_link_preview", "links")

    # ---- text rules (normalize once)
    raw = m.text or m.caption or ""
    text = d.normalize(raw) if raw else ""

    if raw:
        # Raid ("كسرة") posts first, so they are classed as critical rather
        # than as an ordinary link or word violation.
        crit = f["raid_emergency"]
        if f["anti_kasra"] and d.contains_kasra(raw):
            return Verdict("v.kasra", "words", critical=crit)
        if f["anti_raid"] and d.raid_score(raw) >= 3:
            return Verdict("v.raid", "words", critical=crit)
        if f["block_profanity"] and d.contains_profanity(raw):
            return Verdict("v.profanity", "words")

    if f["block_links"] and not (f["links_admins_only"] and admin):
        if _link_violation(m, text, _whitelist(tuple(s["link_whitelist"]))):
            return Verdict("v.link", "links")

    if text:
        if s["max_length"] and len(raw) > s["max_length"]:
            return Verdict("v.length", detail=f"{len(raw)}/{s['max_length']}")
        if f["block_phone_numbers"] and d.contains_phone(text):
            return Verdict("v.phone", "links")
        if s["forbidden_words_enabled"] and len(store.matcher):
            hit = store.matcher.find(d.normalize_words(raw))
            if hit:
                return Verdict("v.word", "words", detail=hit)
        mode = s["english_mode"]
        if mode != "disabled" and d.contains_english(text):
            exempt = (mode == "admins_only" and admin) or (
                mode == "selected_users" and actor.user_id in s["english_users"])
            if not exempt:
                return Verdict("v.english", "english")
        if f["anti_mass_mention"] and d.count_mentions(text) >= s["mention_threshold"]:
            return Verdict("v.mention")
        if f["anti_spam_hashtags"] and d.count_hashtags(text) >= s["hashtag_threshold"]:
            return Verdict("v.hashtag")

    # ---- behaviour rules, tracked per channel and per signature.
    if rates is None:
        return None
    author = (m.chat.id, actor.user_id or (m.author_signature and d.normalize(m.author_signature)) or "channel")
    if f["anti_duplicate"]:
        sig = media_signature(m) or (hashlib.blake2b(text.strip().encode(), digest_size=12).hexdigest()
                                     if text.strip() else None)
        if sig and rates.duplicate(author, sig, s["duplicate_window"], s["duplicate_repeat"]):
            return Verdict("v.duplicate", "flood")
    if f["anti_flood"]:
        burst = rates.flood(author, m.message_id, s["flood_thresholds"])
        if burst:
            return Verdict("v.flood", "flood", tuple(i for i in burst if i != m.message_id))
    return None


def evaluate_edit(m: Message, actor: Actor, store: Store) -> Verdict | None:
    if _exempt(actor, store):
        return None
    f = store.settings["flags"]
    new_media = media_signature(m)
    old = store.recent_posts.get((m.chat.id, m.message_id))
    if new_media:
        if old is None:  # no record (e.g. after a restart): block if either edit rule is on
            if f["block_edited_text"] or f["block_edited_media"]:
                return Verdict("v.edit_caption" if f["block_edited_text"] else "v.edit_media", "edits_blocked")
            return None
        if old[1] != new_media and f["block_edited_media"]:
            return Verdict("v.edit_media", "edits_blocked")
        if old[1] == new_media and f["block_edited_text"]:
            return Verdict("v.edit_caption", "edits_blocked")
    elif f["block_edited_text"]:
        return Verdict("v.edit_text", "edits_blocked")
    return None
