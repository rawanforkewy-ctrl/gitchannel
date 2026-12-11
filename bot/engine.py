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

from aiogram.types import Message

from . import detectors as d
from .constants import CONTENT_ATTRS, MEDIA_RULES, RICH_KIND_FLAGS, SERVICE_ATTRS
from .content import Content, extract, text_fingerprint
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


_QUOTE_ENTITIES = frozenset({"blockquote", "expandable_blockquote"})
_MEDIA_KINDS = frozenset({"photo", "video", "animation", "audio", "document", "voice", "location"})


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


def _link_violation(c: Content, text: str, wl: re.Pattern | None) -> bool:
    for url in c.urls:
        if not _url_ok(url, wl):
            return True
    if wl is None and ("email" in c.entity_types or "email" in c.kinds):
        return True
    if wl is not None:
        text = wl.sub(" ", text)
    return d.contains_link(text)


def _is_empty(m: Message, c: Content) -> bool:
    if c.text.strip() or c.kinds:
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
    c = extract(m)  # every visible text, URL and embedded media kind
    ents = c.entity_types

    if _in_quiet_hours(s["quiet_hours"], s["utc_offset"]):
        return Verdict("v.quiet")
    if f["block_channel_posts"] and not m.author_signature:
        return Verdict("v.unsigned")
    if f["block_empty"] and _is_empty(m, c):
        return Verdict("v.empty")

    # ---- text: normalize once, raid checks first so they are classed critical
    raw = c.text
    text = d.normalize(raw) if raw else ""
    folded = d.fold_arabic(text) if text else ""
    if folded:
        crit = f["raid_emergency"]
        if f["anti_kasra"] and d.kasra_in(folded):
            return Verdict("v.kasra", "words", critical=crit)
        if f["anti_raid"] and d.raid_score_in(folded) >= 3:
            return Verdict("v.raid", "words", critical=crit)
        if f["anti_similar"] and len(store.samples):
            hit = store.samples.find(folded, s["similarity_threshold"])
            if hit:
                return Verdict("v.similar", "words", detail=f"{int(hit[0] * 100)}%", critical=crit)
        if f["block_profanity"] and d.profanity_in(folded):
            return Verdict("v.profanity", "words")

    # ---- media types (top-level and embedded in rich messages)
    if m.photo or "photo" in c.kinds:
        mode = s["image_mode"]
        if mode == "block_all" or (mode == "admins_only" and not admin):
            return Verdict("v.image", "media")
    for flag, attrs in MEDIA_RULES:
        if f[flag] and any(getattr(m, a, None) for a in attrs):
            if flag == "block_document" and m.animation:  # GIFs also appear as documents
                continue
            return Verdict(f"f.{flag}", "media")
    for kind, flag in RICH_KIND_FLAGS.items():
        if f[flag] and kind in c.kinds:
            return Verdict(f"f.{flag}", "media")
    if f["block_text"] and (m.text or m.rich_message) and not c.kinds & _MEDIA_KINDS \
            and not any(getattr(m, a, None) for a in CONTENT_ATTRS if a != "rich_message"):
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
    if f["block_blockquote"] and (ents & _QUOTE_ENTITIES or "blockquote" in c.kinds):
        return Verdict("f.block_blockquote", "quotes")

    # ---- formatting & extras
    if f["block_spoiler"] and (m.has_media_spoiler or "spoiler" in ents or "spoiler" in c.kinds):
        return Verdict("f.block_spoiler", "media")
    if f["block_custom_emoji"] and ("custom_emoji" in ents or "custom_emoji" in c.kinds):
        return Verdict("f.block_custom_emoji", "media")
    if f["block_buttons"] and c.has_buttons:
        return Verdict("f.block_buttons", "links")
    if f["block_inline_bots"] and m.via_bot:
        return Verdict("f.block_inline_bots", "media")
    if f["block_link_preview"] and m.link_preview_options and not m.link_preview_options.is_disabled \
            and m.link_preview_options.url:
        return Verdict("f.block_link_preview", "links")

    # ---- links (text, hidden links, buttons, rich-message links, previews)
    if f["block_links"] and not (f["links_admins_only"] and admin):
        if _link_violation(c, text, _whitelist(tuple(s["link_whitelist"]))):
            return Verdict("v.link", "links")

    if f["block_usernames"] and ("mention" in ents or "mention" in c.kinds or d.contains_username(text)):
        return Verdict("f.block_usernames", "links")

    if text:
        for flag, pattern in d.SCRIPTS.items():
            if f[flag] and pattern.search(raw):
                return Verdict(f"f.{flag}", "english")
        if f["block_zalgo"] and d.contains_zalgo(raw):
            return Verdict("f.block_zalgo", "english")
        if s["max_length"] and len(raw) > s["max_length"]:
            return Verdict("v.length", detail=f"{len(raw)}/{s['max_length']}")
        if s["max_emoji"]:
            n = d.count_emoji(raw) + sum(1 for e in (m.entities or []) + (m.caption_entities or [])
                                         if e.type == "custom_emoji")
            if n > s["max_emoji"]:
                return Verdict("v.emoji", detail=f"{n}/{s['max_emoji']}")
        if f["block_phone_numbers"] and (d.contains_phone(text) or "phone" in c.kinds):
            return Verdict("v.phone", "links")
        if s["forbidden_words_enabled"] and len(store.matcher):
            hit = store.matcher.find(folded)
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

    # ---- behaviour rules, per channel and per signature. An album counts as one post.
    if rates is None:
        return None
    if m.media_group_id and rates.album_seen((m.chat.id, m.media_group_id)):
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
    """Only a real change of the visible text or the media is an edit.
    Buttons changed by a reactions/comments bot are not. When the original
    is unknown (older than the bot's records) we do not guess: the content
    rules still run on the edited post."""
    if _exempt(actor, store):
        return None
    f = store.settings["flags"]
    old = store.post_record(m.chat.id, m.message_id)
    if old is None:
        return None
    old_fp, old_media = old
    new_media = media_signature(m)
    if new_media != old_media and f["block_edited_media"]:
        return Verdict("v.edit_media", "edits_blocked")
    if text_fingerprint(m) != old_fp and f["block_edited_text"]:
        return Verdict("v.edit_caption" if new_media else "v.edit_text", "edits_blocked")
    return None
