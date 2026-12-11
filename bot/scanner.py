"""Background media checks for a published post.

A post first passes the instant text rules (microseconds). If it shows
anything visual (photo, video, GIF, sticker of any kind, file, video note,
live or paid photo, a picture inside a rich message, quoted media from
another chat), every picture is checked here, in the background:

1. raid fingerprints: a picture/video/sticker of a known raid post is caught
   from its file id or its fingerprint (re-uploads in other sizes too);
2. porn / nudity (nsfw.py);
3. text inside pictures, stickers and video frames (OCR), run through the
   raid rules.

The heavy work runs in the media worker process (workers.py). Known files
are judged without downloading anything.
"""
from __future__ import annotations

import asyncio
import logging
import os
import tempfile
import time
from collections import OrderedDict
from dataclasses import dataclass, replace

from aiogram.types import Animation, Document, LivePhoto, Message, PhotoSize, Sticker, Video, VideoNote

from . import media_jobs, nsfw, sentinel
from .engine import Actor, Verdict, evaluate_ocr, is_exempt
from .media_jobs import Result
from .metrics import metrics
from .workers import WorkerError, pool

log = logging.getLogger(__name__)

MAX_DOWNLOAD = 20 * 1024 * 1024  # Bot API getFile limit
MAX_TARGETS = 6  # pictures checked per post
MAX_INFLIGHT = 64  # beyond this (a raid), new posts skip media checks; emergency mode handles raids
VIDEO_FRAMES = 6

_cache: OrderedDict[str, Result] = OrderedDict()  # file_unique_id -> result
_inflight = 0
_dl: dict = {}  # event loop -> download semaphore

# Containers whose media is not "shown by this post" (or handled elsewhere).
_SKIP = frozenset({"reply_to_message", "pinned_message", "chat", "sender_chat", "from_user", "reply_markup",
                   "forward_origin", "via_bot", "sender_business_bot", "new_chat_photo", "chat_background_set",
                   "thumbnail", "quote", "entities", "caption_entities", "link_preview_options",
                   "users_shared", "chat_shared", "giveaway", "giveaway_winners", "giveaway_created"})
_OWN = ("photo", "video", "animation", "video_note", "sticker", "document", "live_photo", "paid_media")
_VISUAL = _OWN + ("rich_message", "external_reply", "game")


@dataclass(slots=True)
class Target:
    kind: str  # "image" | "video" | "thumb"
    file_id: str
    fuid: str  # identity of the original file (same for forwarded copies)
    size: int = 0
    thumb: str | None = None


def has_visual(m: Message) -> bool:
    return any(getattr(m, a, None) for a in _VISUAL)


def targets(m, big_photo: bool = False) -> list[Target]:
    found: dict[str, Target] = {}

    def add(t: Target | None) -> None:
        if t is not None and t.fuid not in found and len(found) < MAX_TARGETS:
            found[t.fuid] = t

    def photo(sizes: list[PhotoSize]) -> Target | None:
        if not sizes:
            return None
        pick = sizes[-1] if big_photo else next((p for p in sizes if max(p.width, p.height) >= 640), sizes[-1])
        return Target("image", pick.file_id, sizes[-1].file_unique_id, pick.file_size or 0)

    def video(v) -> Target:
        th = getattr(v, "thumbnail", None)
        return Target("video", v.file_id, v.file_unique_id, v.file_size or 0, th.file_id if th else None)

    def sticker(s: Sticker) -> Target | None:
        if s.is_video:
            return video(s)
        if s.is_animated:  # Lottie vector animation: its thumbnail is the only picture
            return Target("thumb", s.thumbnail.file_id, s.file_unique_id) if s.thumbnail else None
        return Target("image", s.file_id, s.file_unique_id, s.file_size or 0)

    def document(d: Document) -> Target | None:
        mime, size = (d.mime_type or "").lower(), d.file_size or 0
        th = d.thumbnail.file_id if d.thumbnail else None
        if mime == "image/gif" or mime.startswith("video/"):
            return Target("video", d.file_id, d.file_unique_id, size, th)
        if mime.startswith("image/") and size <= MAX_DOWNLOAD:
            return Target("image", d.file_id, d.file_unique_id, size)
        return Target("thumb", th, d.file_unique_id) if th else None

    def walk(obj, depth: int) -> None:
        if obj is None or depth > 7 or len(found) >= MAX_TARGETS:
            return
        if isinstance(obj, list):
            if obj and isinstance(obj[0], PhotoSize):
                add(photo(obj))
                return
            for x in obj:
                walk(x, depth + 1)
            return
        if isinstance(obj, (Video, Animation, VideoNote)):
            add(video(obj))
        elif isinstance(obj, Sticker):
            add(sticker(obj))
        elif isinstance(obj, Document):
            add(document(obj))
        elif isinstance(obj, LivePhoto):
            add(photo(obj.photo) if obj.photo else video(obj))
        else:
            fields = getattr(type(obj), "model_fields", None)
            if not fields:
                return
            for name in fields:
                if name not in _SKIP:
                    v = getattr(obj, name, None)
                    if v is not None and not isinstance(v, (str, int, float, bool)):
                        walk(v, depth + 1)

    for attr in _OWN:  # the post's own media first, then anything embedded or quoted
        walk(getattr(m, attr, None), 1)
    walk(m, 0)
    return list(found.values())


# --------------------------------------------------------------- download
def _download_gate() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    if loop not in _dl:
        _dl.clear()
        _dl[loop] = asyncio.Semaphore(3)
    return _dl[loop]


async def _download(bot, file_id: str) -> bytes:
    async with _download_gate():
        t = time.perf_counter()
        buf = await bot.download(file_id, timeout=30)
        metrics.add("dl_ms", (time.perf_counter() - t) * 1000)
        return buf.read()


async def _download_file(bot, file_id: str) -> str:
    fd, path = tempfile.mkstemp(suffix=".media")
    os.close(fd)
    async with _download_gate():
        t = time.perf_counter()
        await bot.download(file_id, destination=path, timeout=60)
        metrics.add("dl_ms", (time.perf_counter() - t) * 1000)
    return path


def _remember(fuid: str, r: Result) -> None:
    _cache[fuid] = r
    _cache.move_to_end(fuid)
    while len(_cache) > 4000:
        _cache.popitem(last=False)


# ------------------------------------------------------------------ judge
async def judge(guard, t: Target, *, level: str, deep: bool, want_nsfw: bool, want_ocr: bool) -> Result:
    """Everything known about one picture/video. Cheap answers first."""
    st = guard.store
    if t.fuid in st.media_raid:
        return Result(known="raid")
    if want_nsfw and t.fuid in st.media_bad:
        return Result(score=nsfw.Score(1.0, "known"), known="porn")
    cached = _cache.get(t.fuid)
    if cached is not None and (cached.ocr or not want_ocr):
        metrics.bump("nsfw_cache")
        return cached
    allowed = t.fuid in st.media_ok
    nsfw_here = want_nsfw and not allowed
    raid, bad, ok = tuple(st.hash_raid), tuple(st.hash_bad), tuple(st.hash_ok)
    if allowed and not want_ocr and not raid:
        return Result(known="allowed")  # nothing left to check: no download
    r = Result()
    t0 = time.perf_counter()
    if t.kind in ("image", "thumb") or t.thumb:
        data = await _download(guard.bot, t.file_id if t.kind != "video" else t.thumb)
        r = await pool.run(media_jobs.image_job, data, raid, bad, ok, nsfw_here, want_ocr)
    if t.kind == "video" and r.known is None and deep and 0 < t.size <= MAX_DOWNLOAD:
        threshold = nsfw.LEVELS.get(level, nsfw.LEVELS["balanced"])
        if (nsfw_here and r.score.at(level) < threshold) or want_ocr:
            path = await _download_file(guard.bot, t.file_id)
            try:
                full = await pool.run(media_jobs.video_job, path, raid, bad, nsfw_here, want_ocr, VIDEO_FRAMES)
            finally:
                try:
                    os.unlink(path)
                except OSError:
                    pass
            r = _merge(r, full)
    metrics.add("nsfw_ms", (time.perf_counter() - t0) * 1000)
    metrics.bump("nsfw_images")
    if allowed and r.known is None:
        r.known = "allowed"
    _remember(t.fuid, r)
    return r


def _merge(thumb: Result, full: Result) -> Result:
    best = full if (full.known or full.score.risk >= thumb.score.risk) else thumb
    return replace(best, hashes=thumb.hashes + full.hashes,
                   text="\n".join(x for x in (thumb.text, full.text) if x.strip()), ocr=thumb.ocr or full.ocr)


# ------------------------------------------------------------------ posts
def restore_info(m: Message) -> dict | None:
    """How to put a single (non-album) post back if an owner says it was a mistake."""
    if m.media_group_id:
        return None
    for kind in ("photo", "video", "animation", "document", "sticker", "video_note"):
        obj = getattr(m, kind, None)
        if obj:
            return {"kind": kind, "file_id": obj[-1].file_id if kind == "photo" else obj.file_id,
                    "caption": m.caption, "entities": m.caption_entities, "spoiler": bool(m.has_media_spoiler)}
    return None


async def restore(guard, chat_id: int, info: dict) -> None:
    bot, kind = guard.bot, info["kind"]
    send = {"photo": bot.send_photo, "video": bot.send_video, "animation": bot.send_animation,
            "document": bot.send_document, "sticker": bot.send_sticker, "video_note": bot.send_video_note}[kind]
    kw: dict = {}
    if kind not in ("sticker", "video_note"):
        kw = {"caption": info["caption"], "caption_entities": info["entities"], "parse_mode": None}
    if kind in ("photo", "video", "animation") and info.get("spoiler"):
        kw["has_spoiler"] = True
    await send(chat_id, info["file_id"], **kw)


def wants(guard, m: Message) -> tuple[bool, bool, bool]:
    """(porn check, OCR, raid fingerprints) that apply to this post."""
    st = guard.store
    f = st.settings["flags"]
    want_nsfw = f["block_nsfw"] and nsfw.engine.available()
    want_ocr = f["ocr_images"] and sentinel.ocr_available()
    want_raid = f["anti_raid"] and bool(st.media_raid or st.hash_raid)
    return want_nsfw, want_ocr, want_raid


async def scan_post(guard, m: Message, actor: Actor) -> None:
    """Spawned for every accepted post that shows something visual."""
    global _inflight
    st = guard.store
    if is_exempt(actor, st):
        return
    want_nsfw, want_ocr, want_raid = wants(guard, m)
    if not (want_nsfw or want_ocr or want_raid):
        return
    if _inflight >= MAX_INFLIGHT:
        metrics.bump("scan_skipped")
        return
    _inflight += 1
    t0 = time.perf_counter()
    try:
        v = await media_verdict(guard, m, want_nsfw, want_ocr)
        if v:
            if not v.observe:
                st.forget_post(m.chat.id, m.message_id)
            await guard.enforce(m, actor, v)
    except WorkerError as e:
        log.warning("Media check of %s/%s lost: %s", m.chat.id, m.message_id, e)
    except Exception:  # noqa: BLE001 - a media check must never break the bot
        log.exception("Media scan failed for %s/%s", m.chat.id, m.message_id)
    finally:
        _inflight -= 1
        metrics.add("scan_ms", (time.perf_counter() - t0) * 1000)


async def media_verdict(guard, m: Message, want_nsfw: bool, want_ocr: bool) -> Verdict | None:
    st = guard.store
    s, f = st.settings, st.settings["flags"]
    level = s["nsfw_level"] if s["nsfw_level"] in nsfw.LEVELS else "balanced"
    threshold = nsfw.LEVELS[level]
    if want_nsfw:
        st.bump("nsfw_scanned")
    texts: list[str] = []
    for t in targets(m):
        r = await judge(guard, t, level=level, deep=f["nsfw_video"], want_nsfw=want_nsfw, want_ocr=want_ocr)
        if r.known == "raid" and f["anti_raid"]:
            obs = "anti_raid" in s["observe"]
            return Verdict("v.raid_media", "words", detail="fingerprint", critical=f["raid_emergency"] and not obs,
                           observe=obs)
        if want_nsfw and r.known != "allowed" and t.fuid not in st.media_ok:  # owner's "Mistake" wins over the cache
            risk = r.score.at(level)
            if risk >= threshold:
                if r.known != "porn" and risk >= nsfw.LEARN and r.hash is not None:
                    st.mark_media(t.fuid, r.hash, True, 0)  # re-uploads are now caught instantly
                obs = "block_nsfw" in s["observe"]
                ref = guard.new_ref({"code": "v.nsfw", "chat": m.chat.id, "fuid": t.fuid, "hash": r.hash,
                                     "restore": restore_info(m)})
                return Verdict("v.nsfw", "nsfw", detail="known" if r.known == "porn" else r.score.short(),
                               critical=f["nsfw_emergency"] and risk >= nsfw.CRITICAL and not obs,
                               ref=ref, observe=obs, soft=risk < nsfw.CRITICAL)
        if r.text.strip():
            texts.append(r.text)
    if texts:
        v = evaluate_ocr("\n".join(texts), st)
        if v:
            metrics.bump("ocr_hits")
            return v
    return None


# --------------------------------------------------------- raid learning
async def learn_raid(guard, m: Message, by: int = 0) -> dict:
    """Remember a raid post: its text (so re-posts and close variants are
    caught) and every picture/video/sticker in it (so the same media is
    caught instantly, even re-uploaded). Returns what was learned, so an
    owner's "Mistake" can undo it."""
    from .content import extract

    st = guard.store
    learned: dict = {"sample": None, "media": []}
    text = extract(m).text.strip()
    if len(text) >= 12 and st.add_sample(text, by):
        learned["sample"] = text
    for t in targets(m):
        if t.fuid in st.media_raid:
            continue
        h = None
        try:
            fid = t.file_id if t.kind != "video" else t.thumb
            if fid:
                h = await pool.run(media_jobs.hash_job, await _download(guard.bot, fid))
        except Exception as e:  # noqa: BLE001 - the file id alone is still worth remembering
            log.info("Could not fingerprint %s: %s", t.fuid, e)
        st.mark_raid(t.fuid, h, by)
        learned["media"].append((t.fuid, h))
        _cache.pop(t.fuid, None)
    if learned["sample"] or learned["media"]:
        st.audit(by, "raid_learned", m.chat.id, True,
                 f"text={bool(learned['sample'])} media={len(learned['media'])}")
    return learned


def unlearn_raid(guard, learned: dict) -> None:
    st = guard.store
    if learned.get("sample"):
        st.remove_sample(learned["sample"])
    for fuid, h in learned.get("media", []):
        st.unmark_raid(fuid, h)
        _cache.pop(fuid, None)


# --------------------------------------------------------------- /scan tool
async def explain(guard, m: Message) -> list[tuple[Target, nsfw.Score, float, str]]:
    """Owner's test tool: full scores and text for every picture in a
    message, ignoring the cache and the remembered lists."""
    out = []
    want_ocr = sentinel.ocr_available()
    for t in targets(m):
        t0 = time.perf_counter()
        r = Result()
        fid = t.file_id if t.kind != "video" else t.thumb
        if fid:
            r = await pool.run(media_jobs.image_job, await _download(guard.bot, fid), (), (), (), True, want_ocr)
        if t.kind == "video" and 0 < t.size <= MAX_DOWNLOAD:
            path = await _download_file(guard.bot, t.file_id)
            try:
                r = _merge(r, await pool.run(media_jobs.video_job, path, (), (), True, want_ocr, VIDEO_FRAMES))
            finally:
                os.unlink(path)
        out.append((t, r.score, (time.perf_counter() - t0) * 1000, r.text.strip()))
    return out


async def warm() -> int:
    """Start the media worker and load the models before the first picture."""
    return await pool.run(media_jobs.warm, timeout=180)
