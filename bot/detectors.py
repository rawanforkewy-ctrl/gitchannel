"""Pure, precompiled detection functions. No I/O, no Telegram objects here,
so they are trivially fast and unit-testable.
"""
from __future__ import annotations

import re
import time
import unicodedata
from collections import defaultdict, deque

# ---------------------------------------------------------------- normalizing
_INVISIBLE = dict.fromkeys(
    map(ord, "​‌‍‎‏⁠⁡⁢⁣⁤﻿­͏᠎؜"),
    None,
)
_ARABIC_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_ARABIC_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"})
# Letter classes for the kasra detector. Every Arabic/Latin spelling of the
# same sound maps to one class letter, then the word's class skeleton must
# match a known spelling *exactly* (no fuzzy matching: that flagged "شكرا").
_KASRA_CLASSES = str.maketrans({
    "ك": "K", "k": "K", "c": "K", "q": "K",
    "س": "S", "ص": "S", "s": "S",
    "ر": "R", "r": "R",
    "ه": "H", "h": "H",  # ة is already folded to ه
    "ا": "A", "ت": "T", "t": "T", "ي": "Y", "ن": "N", "n": "N",
    "و": "W", "ف": "F", "ب": "B", "ل": "L",
    "a": "v", "e": "v", "i": "v", "o": "v", "u": "v", "y": "v",
})
_KASRA_WORD = re.compile(
    r"(?:[WF]?(?:B?AL|LL|[BL])?)"            # Arabic prefixes: و ف ب ل ال لل وال بال
    r"(?:Kv?Sv?R(?:H|AT|vH?|vT)"              # كسرة كسرات kasra kasrah ksrh ksra kasrat
    r"|K[Yv]RN[Av]"                           # كيرنا kyrna
    r"|K[Yv]RH)"                              # كيره
)
_HAS_K = re.compile("[كkcq]")
_LETTERS_ONLY = re.compile(r"[^\w]|[\d_]")


def normalize(text: str) -> str:
    """NFKC (turns ｆｕｌｌｗｉｄｔｈ / 𝐛𝐨𝐥𝐝 letters into plain ones), strips
    invisible characters and lowercases."""
    return unicodedata.normalize("NFKC", text).translate(_INVISIBLE).casefold()


def normalize_words(text: str) -> str:
    """normalize() plus Arabic folding (no diacritics/tatweel, unified alef/yaa/taa)."""
    return _ARABIC_DIACRITICS.sub("", normalize(text)).translate(_ARABIC_MAP)


def _kasra_skeleton(letters: str) -> str:
    out: list[str] = []
    for ch in letters.translate(_KASRA_CLASSES):
        if not out or out[-1] != ch:  # "كككسسرة" -> one K, one S
            out.append(ch)
    return "".join(out)


def contains_kasra(text: str) -> bool:
    """Whole-word match of "كسرة" and its disguises: separators inside the
    word (ك.س.ر.ة, كسـ،ـرة, k-s-r-a), spaced or line-split letters (ك س ر ة),
    repeated letters, mixed scripts, Arabic prefixes (الكسرة, والكسرات).
    Ordinary words that merely contain similar letters are never matched."""
    norm = normalize_words(text)
    if not _HAS_K.search(norm):
        return False
    words = [_LETTERS_ONLY.sub("", w) for w in norm.split()]
    words = [w for w in words if w]
    for i, w in enumerate(words):
        if len(w) > 3:
            # A long word can only match on its own, and only if it has a K.
            if len(w) <= 12 and _HAS_K.search(w) and _KASRA_WORD.fullmatch(_kasra_skeleton(w)):
                return True
            continue
        # Short fragment: alone, or re-joined with the next short ones ("ك س ر ة", "كس رة").
        joined = w
        for nxt in words[i + 1:i + 4]:
            if len(nxt) > 3:
                break
            joined += nxt
            if _HAS_K.search(joined) and _KASRA_WORD.fullmatch(_kasra_skeleton(joined)):
                return True
    return False
    for i, w in enumerate(words):
        if _KASRA_WORD.fullmatch(_kasra_skeleton(w)):
            return True
        # Re-join a run of short fragments: "ك س ر ة", "كس رة", "كسر ة".
        if len(w) <= 3:
            joined = w
            for nxt in words[i + 1:i + 4]:
                if len(nxt) > 3:
                    break
                joined += nxt
                if _KASRA_WORD.fullmatch(_kasra_skeleton(joined)):
                    return True
    return False


# ------------------------------------------------------------ raid posts
# Severe insults (after normalize_words: no diacritics, unified alef/yaa/taa).
_PROFANITY = re.compile(
    r"(?<!\w)(?:كس\s*(?:ام|اخت|ال)\w*|كسمك\w*|كسختك\w*|كسامك\w*|[ا]?نيج\w*|منيو[كج]\w*|قحبه|[گك]حبه|"
    r"عرص\w*|ابن\s+(?:القحبه|الكلب|الزانيه)|طيز\w*|زب(?:ي|ك|كم)?)(?!\w)"
)
_RAID_MARKERS = (
    re.compile(r"(?<![a-z])team\s+[a-z0-9_]{2,}|(?<!\w)تيم\s+\w+"),
    re.compile(r"(?<![a-z])hack(?:ed|er|ers|ing)?(?![a-z])|(?<!\w)(?:تهكير|اختراق|مخترق|هكر|هكرز|تم\s+السيطره)(?!\w)"),
    re.compile(r"(?<![a-z])(?:t\.me|telegram\.me)/|(?<!\w)@[a-z0-9_]{4,}"),
    re.compile(r"don.?t\s+play\s+with\s+us|(?<![a-z])owned(?![a-z])|(?<![a-z])by\s+@?[a-z0-9_]{3,}"),
)


def contains_profanity(text: str) -> bool:
    return bool(_PROFANITY.search(normalize_words(text)))


def raid_score(text: str) -> int:
    """Signs of a raid ("كسرة") post: insults, a team name, hacking words,
    a Telegram handle/link, typical taunts. 3+ is treated as a raid."""
    n = normalize_words(text)
    score = 2 if _PROFANITY.search(n) else 0
    score += sum(1 for r in _RAID_MARKERS if r.search(n))
    return score


# ---------------------------------------------------------------------- links
_COMMON_TLDS = (
    "com|net|org|io|ai|me|co|info|biz|xyz|app|dev|site|online|store|shop|link|live|top|"
    "tv|cc|ws|gg|ly|to|ru|uk|us|de|fr|iq|sa|ae|eg|tr|ir|in|cn|news|click|pro|club|vip|win"
)
# Obfuscated dots: "x dot com", "x[.]com", "x(dot)com", "x نقطة com", "x,com", "x۔com"
_OBFUSCATED_DOT = re.compile(
    r"\s*(?:[\[\(\{<]\s*(?:\.|dot|نقطه|نقطة)\s*[\]\)\}>]|\s(?:dot|نقطه|نقطة)\s)\s*"
    r"|[。．｡․۔·•∙]"
)
_COMMA_DOT = re.compile(r"(?<=\w)\s*[,،]\s*(?=(?:" + _COMMON_TLDS + r")\b)")
_SPACED_DOT = re.compile(r"[\w-]+(?:\s+\.\s*|\s*\.\s+)(?:" + _COMMON_TLDS + r")\b")

# The strict rule requested: ANY "<something>.<2+ latin letters>" is a link
# (k.com, k.xx, abc.qwe, موقع.com, file.txt). Digits-only endings (3.14) are not.
_ANY_DOMAIN = re.compile(r"(?<![\w-])[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}")
_SCHEME = re.compile(r"\b[a-z][a-z0-9+.-]{1,15}://|\btg:|\bwww\d?\.")
_IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
_MARKUP_LINK = re.compile(r"\[[^\]]+\]\([^)]+\)|<a\s[^>]*href", re.I)


def contains_link(text: str) -> bool:
    """`text` must already be normalize()d."""
    if not text:
        return False
    t = _COMMA_DOT.sub(".", _OBFUSCATED_DOT.sub(".", text))
    if "." in t and (_ANY_DOMAIN.search(t) or _IPV4.search(t) or _SPACED_DOT.search(t)):
        return True
    return bool(_SCHEME.search(t) or _MARKUP_LINK.search(t))


# --------------------------------------------------------------------- phones
_PHONE = re.compile(r"(?<!\w)(?:\+|00)?\(?\d[\d\s\-()]{5,}\d(?!\w)")


def contains_phone(text: str) -> bool:
    for m in _PHONE.finditer(text):
        n = sum(c.isdigit() for c in m.group())
        if 7 <= n <= 15:
            return True
    return False


# -------------------------------------------------------------------- english
_LATIN = re.compile(r"[a-z]")


def contains_english(text: str) -> bool:
    """`text` must already be normalize()d (lowercased, NFKC)."""
    return bool(_LATIN.search(text))


# ----------------------------------------------------------- mentions/hashtags
_MENTION = re.compile(r"@\w{4,32}")
_HASHTAG = re.compile(r"#\w+")


def count_mentions(text: str) -> int:
    return len(_MENTION.findall(text))


def count_hashtags(text: str) -> int:
    return len(_HASHTAG.findall(text))


# ------------------------------------------------------------ forbidden words
class WordMatcher:
    """All forbidden words compiled into ONE regex (whole-word, case and
    diacritic insensitive). Rebuilt only when the list changes, so a check is
    a single regex scan no matter how many words there are."""

    __slots__ = ("_regex", "_substr", "_original")

    def __init__(self, words: list[str]):
        self._original: dict[str, str] = {}
        whole: list[str] = []
        self._substr: list[str] = []
        for w in words:
            n = normalize_words(w).strip()
            if not n:
                continue
            self._original.setdefault(n, w)
            if any(not (c.isalnum() or c.isspace()) for c in n):
                self._substr.append(n)  # words with symbols: plain substring
            else:
                whole.append(r"\s+".join(map(re.escape, n.split())))
        whole.sort(key=len, reverse=True)
        self._regex = re.compile(r"(?<!\w)(?:" + "|".join(whole) + r")(?!\w)") if whole else None

    def find(self, normalized_words_text: str) -> str | None:
        if self._regex is not None:
            m = self._regex.search(normalized_words_text)
            if m:
                key = " ".join(m.group().split())
                return self._original.get(key, m.group())
        for s in self._substr:
            if s in normalized_words_text:
                return self._original[s]
        return None

    def __len__(self) -> int:
        return len(self._original)


# ------------------------------------------------------ flood and duplicates
class RateTracker:
    """In-memory sliding windows per (author). Nothing here needs to survive
    a restart, so it never touches the database."""

    def __init__(self) -> None:
        self._posts: dict[object, deque] = defaultdict(deque)  # (ts, message_id)
        self._content: dict[object, deque] = defaultdict(deque)  # (ts, signature)

    def flood(self, author: object, message_id: int, thresholds: list) -> list[int] | None:
        now = time.monotonic()
        dq = self._posts[author]
        dq.append((now, message_id))
        horizon = max((w for _, w in thresholds), default=0)
        while dq and now - dq[0][0] > horizon:
            dq.popleft()
        window = 0
        for count, seconds in thresholds:
            if sum(1 for ts, _ in dq if now - ts <= seconds) >= count:
                window = max(window, seconds)
        if not window:
            return None
        burst = [mid for ts, mid in dq if now - ts <= window]
        dq.clear()
        return burst

    def duplicate(self, author: object, signature: str, window: int, repeat: int) -> bool:
        now = time.monotonic()
        dq = self._content[author]
        dq.append((now, signature))
        while dq and now - dq[0][0] > window:
            dq.popleft()
        if sum(1 for _, s in dq if s == signature) >= repeat:
            self._content[author] = deque(x for x in dq if x[1] != signature)
            return True
        return False

    def gc(self) -> None:
        """Drop empty/stale keys (called periodically)."""
        now = time.monotonic()
        for store in (self._posts, self._content):
            for key in [k for k, dq in store.items() if not dq or now - dq[-1][0] > 3600]:
                del store[key]
