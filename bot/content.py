"""Deep content extraction.

A post's visible text is not only `text`/`caption`: poll questions and
options, checklist tasks, venue names, contact names, file names, game and
invoice titles, giveaway prizes, button labels and URLs, link previews and
— above all — rich messages (Bot API 10.1), which are whole documents made
of paragraphs, quotes, tables, buttons, photos and videos. Anything the
engine does not read is a bypass, so every rule works on what this module
returns.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from aiogram.types import InlineKeyboardMarkup, Message
from pydantic import BaseModel

# Message fields whose nested objects carry user-visible text.
_TEXT_HOLDERS = ("poll", "checklist", "venue", "contact", "game", "invoice", "giveaway", "giveaway_winners",
                 "rich_message", "location")
# Never text: identifiers, technical values, discriminators.
_SKIP_FIELDS = frozenset({
    "file_id", "file_unique_id", "mime_type", "type", "custom_emoji_id", "id", "persistent_id", "language",
    "thumbnail", "currency", "start_parameter", "vcard", "foursquare_id", "foursquare_type",
    "google_place_id", "google_place_type", "media_group_id", "query_id", "callback_data", "pay",
    "anchor_name", "name_anchor", "date", "unix_time", "date_time_format",
})
_URL_FIELDS = frozenset({"url"})

# Rich block / rich text class name -> what it means for the rules.
_RICH_KIND = {
    "RichBlockPhoto": "photo", "RichBlockVideo": "video", "RichBlockAnimation": "animation",
    "RichBlockAudio": "audio", "RichBlockDocument": "document", "RichBlockVoiceNote": "voice",
    "RichBlockMap": "location", "RichBlockButtons": "buttons",
    "RichBlockBlockQuotation": "blockquote", "RichBlockExpandableBlockQuotation": "blockquote",
    "RichBlockPullQuotation": "blockquote",
    "RichTextSpoiler": "spoiler", "RichTextCustomEmoji": "custom_emoji", "RichTextEmailAddress": "email",
    "RichTextPhoneNumber": "phone", "RichTextUrl": "url", "RichTextMention": "mention",
}


@dataclass(slots=True)
class Content:
    text: str = ""  # all visible text, one block per line
    urls: list[str] = field(default_factory=list)  # explicit URLs (entities, buttons, rich links, previews)
    kinds: set[str] = field(default_factory=set)  # media/format kinds found inside rich messages & co.
    entity_types: set[str] = field(default_factory=set)
    has_buttons: bool = False


def _walk(obj, name: str, out_text: list[str], c: Content, depth: int = 0) -> None:
    if depth > 40 or obj is None:
        return
    if isinstance(obj, str):
        if name in _URL_FIELDS or name.endswith("_url"):
            c.urls.append(obj)
        elif name not in _SKIP_FIELDS and obj.strip():
            out_text.append(obj)
        return
    if isinstance(obj, (list, tuple)):
        for item in obj:
            _walk(item, name, out_text, c, depth + 1)
        return
    if isinstance(obj, BaseModel):
        if getattr(obj, "has_spoiler", False) or getattr(obj, "has_media_spoiler", False):
            c.kinds.add("spoiler")
        kind = _RICH_KIND.get(type(obj).__name__)
        if kind:
            c.kinds.add(kind)
            if kind == "buttons":
                c.has_buttons = True
        for fname in type(obj).model_fields:
            value = getattr(obj, fname, None)
            if value is None or fname in _SKIP_FIELDS and not isinstance(value, (BaseModel, list)):
                continue
            if fname in ("login_url", "web_app") and value is not None:
                c.urls.append(getattr(value, "url", "") or "app")
                continue
            _walk(value, fname, out_text, c, depth + 1)


def extract(m: Message) -> Content:
    c = Content()
    parts: list[str] = []
    if m.text:
        parts.append(m.text)
    if m.caption:
        parts.append(m.caption)
    for e in (m.entities or []) + (m.caption_entities or []):
        c.entity_types.add(e.type)
        if e.type == "text_link" and e.url:
            c.urls.append(e.url)
    doc_name = getattr(m.document, "file_name", None) if m.document else None
    if isinstance(doc_name, str):
        parts.append(doc_name)  # "join_t.me_x.apk" is a classic
    if m.audio:
        parts.extend(x for x in (getattr(m.audio, k, None) for k in ("title", "performer", "file_name"))
                     if isinstance(x, str))
    for holder in _TEXT_HOLDERS:
        obj = getattr(m, holder, None)
        if obj is not None:
            _walk(obj, holder, parts, c)
    quote_text = getattr(m.quote, "text", None) if m.quote is not None else None
    if isinstance(quote_text, str):
        parts.append(quote_text)
    kb = m.reply_markup
    if isinstance(kb, InlineKeyboardMarkup):
        c.has_buttons = True
        for row in kb.inline_keyboard:
            for b in row:
                if b.text:
                    parts.append(b.text)
                if b.url:
                    c.urls.append(b.url)
                if b.login_url or b.web_app:
                    c.urls.append(getattr(b.login_url or b.web_app, "url", "") or "app")
    lpo = m.link_preview_options
    if lpo is not None and lpo.url and not lpo.is_disabled:
        c.urls.append(lpo.url)
    c.text = "\n".join(parts)
    return c


def text_fingerprint(m: Message) -> str:
    """What an edit is compared against: the visible text, not the buttons
    (a reactions/comments bot changes buttons constantly)."""
    bare = m.model_copy(update={"reply_markup": None, "link_preview_options": None})
    return hashlib.blake2b(extract(bare).text.strip().encode(), digest_size=10).hexdigest()
