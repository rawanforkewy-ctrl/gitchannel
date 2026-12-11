"""The heavy work on one picture or video, run inside the media worker
process (see workers.py): decode, fingerprint, porn models, OCR.

Everything here is a plain module-level function taking and returning plain
data, so it can cross the process boundary. Nothing here talks to Telegram.
"""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field

from . import nsfw

OCR_FRAMES = 3  # video frames read for text (OCR is the slow part)
HASH_LIMIT = 6  # max differing bits for "the same picture"


@dataclass(slots=True)
class Result:
    score: nsfw.Score = field(default_factory=nsfw.Score)
    hash: int | None = None  # fingerprint of the (worst) picture
    hashes: list[int] = field(default_factory=list)  # every fingerprint seen (for learning raids)
    known: str | None = None  # "raid" | "porn" | "allowed": decided from fingerprints alone
    text: str = ""  # OCR text
    ocr: bool = False  # OCR was attempted


def _ocr_ready() -> bool:
    try:
        import pytesseract  # noqa: F401
    except ImportError:
        return False
    return shutil.which("tesseract") is not None


def ocr(img) -> str:
    """Text in a picture (Arabic + English). Blank or flat pictures are skipped."""
    import cv2
    import pytesseract
    from PIL import Image

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if float(gray.std()) < 12:  # a flat colour / black frame: no text to read
        return ""
    h, w = gray.shape
    if max(h, w) < 400:  # stickers and thumbnails: enlarge so small letters are readable
        k = 400 / max(h, w)
        gray = cv2.resize(gray, (int(w * k), int(h * k)), interpolation=cv2.INTER_CUBIC)
    try:
        return pytesseract.image_to_string(Image.fromarray(gray), lang="ara+eng", timeout=15)
    except (RuntimeError, OSError, pytesseract.TesseractError):
        return ""


def _known(h: int, raid: tuple, bad: tuple, ok: tuple, want_nsfw: bool) -> str | None:
    if raid and nsfw.near(h, raid, HASH_LIMIT):
        return "raid"
    if want_nsfw and bad and nsfw.near(h, bad, HASH_LIMIT):
        return "porn"
    if want_nsfw and ok and nsfw.near(h, ok, 4):
        return "allowed"
    return None


def image_job(data: bytes, raid: tuple, bad: tuple, ok: tuple, want_nsfw: bool, want_ocr: bool) -> Result:
    img = nsfw.decode(data)
    if img is None:
        return Result()
    h = nsfw.dhash(img)
    r = Result(hash=h, hashes=[h], known=_known(h, raid, bad, ok, want_nsfw))
    if r.known in ("raid", "porn"):
        r.score = nsfw.Score(1.0, "known") if r.known == "porn" else nsfw.Score()
        return r
    if want_nsfw and r.known != "allowed":
        r.score = nsfw.engine.score(img)
    if want_ocr and _ocr_ready():
        r.text, r.ocr = ocr(img), True
    return r


def video_job(path: str, raid: tuple, bad: tuple, want_nsfw: bool, want_ocr: bool, frames: int = 6) -> Result:
    shots = nsfw.video_frames(path, frames)
    if not shots:
        return Result()
    hashes = [nsfw.dhash(f) for f in shots]
    r = Result(hashes=hashes)
    for h in hashes:
        k = _known(h, raid, bad, (), want_nsfw)
        if k in ("raid", "porn"):
            r.known, r.hash = k, h
            r.score = nsfw.Score(1.0, "known", frames=len(shots)) if k == "porn" else nsfw.Score()
            return r
    if want_nsfw:
        scores = nsfw.engine.score_many(shots)
        worst = max(range(len(scores)), key=lambda i: scores[i].risk)
        r.score, r.hash = nsfw.combine(scores), hashes[worst]
    else:
        r.hash = hashes[0]
    if want_ocr and _ocr_ready():
        step = max(1, len(shots) // OCR_FRAMES)
        texts = [ocr(f) for f in shots[::step][:OCR_FRAMES]]
        r.text, r.ocr = "\n".join(t for t in texts if t.strip()), True
    return r


def hash_job(data: bytes) -> int | None:
    img = nsfw.decode(data)
    return None if img is None else nsfw.dhash(img)


def status() -> dict:
    """Health probe: answers only if the worker is alive and responsive."""
    rss = 0
    try:
        with open("/proc/self/status") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    rss = int(line.split()[1]) * 1024
    except OSError:
        pass
    return {"pid": os.getpid(), "rss": rss, "models": nsfw.engine.models, "error": nsfw.engine.error,
            "ocr": _ocr_ready()}


def warm() -> int:
    nsfw.engine.load()
    return nsfw.engine.models
