"""Fuzzing: throw thousands of random, malformed and disguised posts at the
bot and check that it never crashes, never hangs, and is never bypassed.

    python tools/fuzz.py                 # 20 000 rounds of each kind
    python tools/fuzz.py --rounds 200000 --seed 7

Three kinds:
* bypass   : known raid/kasra/link texts disguised every way an attacker
             might try (invisible characters, direction marks, diacritics,
             tatweel, lookalike letters, separators, emoji, noise around it).
             Every one must still be caught.
* junk     : random text of every script and symbol: no crash, never slow
             (a slow regular expression would let one post freeze the bot).
* messages : random, half-broken Telegram messages (entities pointing
             outside the text, nested rich messages, odd media): every part
             of the pipeline must survive them.
* files    : corrupted and truncated pictures/videos into the decoders.
"""
from __future__ import annotations

import argparse
import os
import random
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aiogram.types import Message  # noqa: E402

from bot import detectors as d  # noqa: E402
from bot.content import extract, text_fingerprint  # noqa: E402
from bot.engine import Actor, evaluate, evaluate_ocr, media_signature  # noqa: E402
from bot.storage import Store  # noqa: E402

# ----------------------------------------------------------- disguises
INVISIBLE = ["​", "‌", "‍", "⁠", "﻿", "᠎", "­", "͏", "؜",
             "⁡", "⁢", "⁣", "⁤", "\U000e0020", "\U000e0041", "ᅟ", "ㅤ"]
BIDI = ["‪", "‫", "‬", "‭", "‮", "⁦", "⁧", "⁨", "⁩", "‎", "‏"]
MARKS = ["ً", "ٌ", "ٍ", "َ", "ُ", "ِ", "ّ", "ْ", "ٰ", "́", "̈"]
SEPARATORS = [" ", ".", "-", "_", "*", "·", "،", ",", "/", "|", "~", "+", "  "]
ARABIC_VARIANTS = {"ا": "أإآٱ", "ه": "ةۀە", "ة": "هۃ", "ي": "ىیئ", "ى": "يی", "ك": "کڪ", "و": "ؤ"}
LATIN_LOOKALIKE = {"a": "аɑα", "e": "еε", "o": "оο0", "c": "сϲ", "p": "рρ", "x": "хχ", "k": "кκ", "i": "іι1",
                   "s": "ѕ5", "h": "һ", "t": "т", "m": "м", "r": "г", "l": "1ⅼ", "d": "ԁ"}
EMOJI = ["🔥", "😂", "❤️", "👇", "✨", "⚡", "🖤"]
NOISE = ["مرحبا", "صباح الخير", "خبر عاجل", "hello", "news", "💯", "شوفوا", "تابعونا"]

SEEDS = [  # each must always be caught (default settings)
    "كسرة", "كسره", "kasra", "kasrah",
    "ذكرى ستخلد وتكتب في أعماق كس أمكم بكسرة من العظماء - Team Hell",
    "hacked by team hell", "تم اختراق القناة من قبل فريق الهكر",
    "t.me/darkhell18", "example.com", "كس اختك",
]


def disguise(text: str, rng: random.Random, strength: int = 3) -> str:
    """Apply `strength` random disguises that a human reader would still read
    as the same text."""
    chars = list(text)
    for _ in range(strength):
        kind = rng.randrange(9)
        if kind == 0:  # invisible characters between letters
            chars = [c + (rng.choice(INVISIBLE) if rng.random() < 0.5 else "") for c in chars]
        elif kind == 1:  # direction marks
            chars = [c + (rng.choice(BIDI) if rng.random() < 0.3 else "") for c in chars]
        elif kind == 2:  # diacritics on letters
            chars = [c + (rng.choice(MARKS) if c.isalpha() and rng.random() < 0.5 else "") for c in chars]
        elif kind == 3:  # tatweel inside Arabic words
            chars = [c + ("ـ" * rng.randint(1, 3) if "ء" <= c <= "ي" and rng.random() < 0.5 else "")
                     for c in chars]
        elif kind == 4:  # Arabic letter variants
            chars = [rng.choice(ARABIC_VARIANTS[c]) if c in ARABIC_VARIANTS and rng.random() < 0.5 else c
                     for c in chars]
        elif kind == 5:  # Latin lookalikes (Cyrillic/Greek/digits) and case
            chars = [rng.choice(LATIN_LOOKALIKE[c.lower()]) if c.lower() in LATIN_LOOKALIKE and rng.random() < 0.4
                     else (c.upper() if rng.random() < 0.2 else c) for c in chars]
        elif kind == 6:  # one separator between the letters of a word
            sep = rng.choice(SEPARATORS)
            chars = [c + (sep if c.isalpha() and rng.random() < 0.6 else "") for c in chars]
        elif kind == 7:  # emoji and line breaks between words
            chars = [c if c != " " else rng.choice([" ", "\n", f" {rng.choice(EMOJI)} "]) for c in chars]
        else:  # surrounded by ordinary text
            chars = list(f"{rng.choice(NOISE)} {''.join(chars)} {rng.choice(NOISE)}")
    return "".join(chars)


def junk(rng: random.Random) -> str:
    ranges = [(0x20, 0x7e), (0x600, 0x6ff), (0x750, 0x77f), (0x400, 0x4ff), (0x370, 0x3ff), (0x300, 0x36f),
              (0x2000, 0x206f), (0x1f300, 0x1faff), (0xfe70, 0xfeff), (0x4e00, 0x4e80), (0xe0000, 0xe007f),
              (0x10000, 0x1007f), (0xff00, 0xffef)]
    out = []
    for _ in range(rng.choice([1, 5, 40, 300, 3000])):
        lo, hi = rng.choice(ranges)
        out.append(chr(rng.randint(lo, hi)))
    if rng.random() < 0.3:  # long runs of one character (regex worst cases)
        out.append(rng.choice(["a.", ".", "a", " ", "ـ", "​", "@", "-", "/", "x.y"]) * rng.randint(100, 5000))
    return "".join(out)


def _msg(i: int, **extra) -> dict:
    base = {"message_id": i, "date": int(time.time()), "chat": {"id": -100, "type": "channel", "title": "f"}}
    base.update(extra)
    return base


def random_message(rng: random.Random, i: int) -> dict:
    text = junk(rng) if rng.random() < 0.5 else disguise(rng.choice(SEEDS + NOISE), rng, rng.randint(0, 4))
    m: dict = {}
    if rng.random() < 0.5:
        m["text"] = text
    else:
        m["caption"] = text
    ents = []
    for _ in range(rng.randint(0, 6)):
        e = {"type": rng.choice(["bold", "url", "text_link", "mention", "custom_emoji", "blockquote", "spoiler",
                                 "hashtag", "text_mention", "pre", "email", "phone_number"]),
             "offset": rng.randint(-5, len(text) + 20), "length": rng.randint(0, len(text) + 20)}
        if e["type"] == "text_link":
            e["url"] = rng.choice(["https://t.me/x", "tg://user?id=1", "http://a.b", "https://x.com/" + "a" * 500])
        if e["type"] == "custom_emoji":
            e["custom_emoji_id"] = "5368324170671202286"
        if e["type"] == "text_mention":
            e["user"] = {"id": 5, "is_bot": False, "first_name": "x"}
        ents.append(e)
    m["entities" if "text" in m else "caption_entities"] = ents
    photo = [{"file_id": f"f{i}", "file_unique_id": f"u{i}", "width": rng.randint(0, 9000), "height": rng.randint(0, 9000)}]
    choice = rng.randrange(10)
    if choice == 0:
        m["photo"] = photo
    elif choice == 1:
        m["sticker"] = {"file_id": "s", "file_unique_id": f"s{i}", "type": "regular", "width": 512, "height": 512,
                        "is_animated": rng.random() < 0.5, "is_video": rng.random() < 0.5}
    elif choice == 2:
        m["rich_message"] = {"blocks": [{"type": "collage", "blocks": [
            {"type": "photo", "photo": photo},
            {"type": "paragraph", "text": {"type": "plain", "text": text[:200]}} if rng.random() < 0.5 else
            {"type": "divider"}]}]}
    elif choice == 3:
        m["external_reply"] = {"origin": {"type": "hidden_user", "date": 0, "sender_user_name": text[:30] or "x"},
                               "photo": photo}
    elif choice == 4:
        m["reply_markup"] = {"inline_keyboard": [[{"text": text[:60] or "b", "url": "https://t.me/" + "x" * rng.randint(1, 40)}]]}
    elif choice == 5:
        m["poll"] = {"id": "1", "question": text[:255] or "q", "options": [{"text": "a", "voter_count": 0}],
                     "total_voter_count": 0, "is_closed": False, "is_anonymous": True, "type": "regular",
                     "allows_multiple_answers": False}
    elif choice == 6:
        m["document"] = {"file_id": "d", "file_unique_id": f"d{i}", "file_name": text[:100],
                         "mime_type": rng.choice(["image/png", "video/mp4", "application/pdf", "image/gif", ""])}
    elif choice == 7:
        m["forward_origin"] = {"type": "channel", "date": 0, "chat": {"id": -1001, "type": "channel"},
                               "message_id": 1, "author_signature": text[:20]}
    if rng.random() < 0.3:
        m["author_signature"] = disguise(rng.choice(["Ali", "علي", "admin"]), rng, 2)
    if rng.random() < 0.2:
        m["media_group_id"] = str(rng.randint(1, 3))
    return _msg(i, **m)


# ------------------------------------------------------------- runners
def run_bypass(store: Store, rounds: int, rng: random.Random) -> list[tuple[str, str]]:
    actor, missed = Actor("anonymous"), []
    for i in range(rounds):
        seed = rng.choice(SEEDS)
        text = disguise(seed, rng, rng.randint(1, 4))
        m = Message.model_validate(_msg(i, text=text))
        if evaluate(m, actor, store, None) is None:
            missed.append((seed, text))
    return missed


def run_bypass_one(store: Store, text: str) -> bool:
    """True when this text gets through."""
    return evaluate(Message.model_validate(_msg(1, text=text)), Actor("anonymous"), store, None) is None


def run_junk_one(store: Store, text: str) -> tuple[float, str]:
    m = Message.model_validate(_msg(1, text=text))
    t0 = time.perf_counter()
    evaluate(m, Actor("anonymous"), store, None)
    evaluate_ocr(text, store)
    return time.perf_counter() - t0, text


def run_junk(store: Store, rounds: int, rng: random.Random) -> tuple[float, str]:
    actor, worst, worst_text = Actor("anonymous"), 0.0, ""
    for i in range(rounds):
        text = junk(rng)
        m = Message.model_validate(_msg(i, text=text))
        t0 = time.perf_counter()
        evaluate(m, actor, store, None)
        d.normalize(text)
        evaluate_ocr(text, store)
        dt = time.perf_counter() - t0
        if dt > worst:
            worst, worst_text = dt, text
    return worst, worst_text


def run_messages(store: Store, rounds: int, rng: random.Random) -> int:
    """Returns how many random messages Telegram's format accepted (all of which survived)."""
    from bot.scanner import has_visual, targets

    rates = d.RateTracker()
    ok = 0
    for i in range(rounds):
        try:
            m = Message.model_validate(random_message(rng, i))
        except ValueError:
            continue  # not a valid Telegram message: Telegram would never send it
        ok += 1
        actor = Actor(rng.choice(["anonymous", "admin", "unknown_signed"]), rng.choice([None, 55]), "x")
        evaluate(m, actor, store, rates)
        extract(m)
        text_fingerprint(m)
        media_signature(m)
        if has_visual(m):
            targets(m)
    return ok


def run_files(rounds: int, rng: random.Random) -> int:
    import cv2
    import numpy as np

    from bot import media_jobs, nsfw

    img = np.zeros((120, 160, 3), np.uint8)
    cv2.circle(img, (80, 60), 40, (0, 120, 255), -1)
    samples = [cv2.imencode(ext, img)[1].tobytes() for ext in (".jpg", ".png", ".webp", ".bmp")]
    with tempfile.TemporaryDirectory() as tmp:
        clip = os.path.join(tmp, "c.mp4")
        vw = cv2.VideoWriter(clip, cv2.VideoWriter_fourcc(*"mp4v"), 10, (160, 120))
        for k in range(20):
            vw.write(np.full((120, 160, 3), k * 10, np.uint8))
        vw.release()
        video = Path(clip).read_bytes()
        done = 0
        for i in range(rounds):
            src = bytearray(rng.choice(samples + [video]))
            how = rng.randrange(4)
            if how == 0:  # truncated
                src = src[: rng.randint(0, len(src))]
            elif how == 1:  # flipped bytes
                for _ in range(rng.randint(1, 30)):
                    src[rng.randrange(len(src))] = rng.randrange(256)
            elif how == 2:  # random garbage
                src = bytearray(rng.randbytes(rng.randint(0, 4000)))
            # how == 3: intact
            nsfw.decode(bytes(src))
            media_jobs.hash_job(bytes(src))
            if i % 5 == 0:  # videos are slower: fewer rounds
                p = os.path.join(tmp, f"v{i}.bin")
                Path(p).write_bytes(bytes(src))
                nsfw.video_frames(p, 3, budget=1.0)
                os.unlink(p)
            done += 1
    return done


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=20_000)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    with tempfile.TemporaryDirectory() as tmp:
        store = Store(Path(tmp) / "fuzz.db")
        t0 = time.perf_counter()
        missed = run_bypass(store, a.rounds, rng)
        print(f"bypass  : {a.rounds - len(missed)}/{a.rounds} disguised raids caught")
        for seed, text in missed[:15]:
            print(f"   MISSED {seed!r}: {text!r}")
        worst, text = run_junk(store, a.rounds, rng)
        print(f"junk    : {a.rounds} random texts, slowest {worst * 1000:.1f} ms ({len(text)} chars)")
        ok = run_messages(store, a.rounds, rng)
        print(f"messages: {ok} random valid messages survived")
        n = run_files(max(50, a.rounds // 50), rng)
        print(f"files   : {n} corrupted pictures/videos decoded safely")
        print(f"done in {time.perf_counter() - t0:.0f}s")
    return 1 if missed or worst > 0.05 else 0


if __name__ == "__main__":
    raise SystemExit(main())
