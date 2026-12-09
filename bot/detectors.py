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
_KASRA_LETTERS = str.maketrans({
    "ك": "k", "س": "s", "ر": "r", "ه": "h", "ا": "a", "أ": "a", "إ": "a", "آ": "a",
    "ٱ": "a", "ي": "y", "ى": "y", "ئ": "y", "ن": "n", "و": "w", "ؤ": "w", "ل": "l",
})
_KASRA_SEPARATORS = re.compile(r"[\W_]+")
_KASRA_LINE_BREAKS = re.compile(r"[\r\n]+")
_KASRA_TARGETS = ("ksrh", "ksra", "kasra", "kasrah", "ksrah", "kyrna")


def normalize(text: str) -> str:
    """NFKC (turns ｆｕｌｌｗｉｄｔｈ / 𝐛𝐨𝐥𝐝 letters into plain ones), strips
    invisible characters and lowercases."""
    return unicodedata.normalize("NFKC", text).translate(_INVISIBLE).casefold()


def normalize_words(text: str) -> str:
    """normalize() plus Arabic folding (no diacritics/tatweel, unified alef/yaa/taa)."""
    return _ARABIC_DIACRITICS.sub("", normalize(text)).translate(_ARABIC_MAP)


def contains_kasra(text: str) -> bool:
    """Detect close Arabic/Latin spellings, including inserted separators."""
    normalized = _KASRA_LINE_BREAKS.sub("", normalize_words(text))
    if not any(char in normalized for char in ("ك", "k")) or not any(char in normalized for char in ("ر", "r")):
        return False
    tokens = [t for t in _KASRA_SEPARATORS.split(normalized.translate(_KASRA_LETTERS)) if t]

    def close_match(value: str) -> bool:
        for target in _KASRA_TARGETS:
            min_len, max_len = len(target) - 1, len(target) + 1
            for start in range(len(value)):
                for size in range(min_len, max_len + 1):
                    end = start + size
                    if end <= len(value) and _within_one_edit(value[start:end], target):
                        return True
        return False

    if any(close_match(token) for token in tokens):
        return True

    # Also join nearby short chunks such as "ك س ر ة" without merging words.
    for start, token in enumerate(tokens):
        if len(token) > 2:
            continue
        joined = ""
        for part in tokens[start:start + 5]:
            if len(part) > 2:
                break
            joined += part
            if close_match(joined):
                return True
    return False


def _within_one_edit(left: str, right: str) -> bool:
    if abs(len(left) - len(right)) > 1:
        return False
    i = j = edits = 0
    while i < len(left) and j < len(right):
        if left[i] == right[j]:
            i += 1
            j += 1
            continue
        edits += 1
        if edits > 1:
            return False
        if len(left) == len(right):
            i += 1
            j += 1
        elif len(left) > len(right):
            i += 1
        else:
            j += 1
    return edits + (len(left) - i) + (len(right) - j) <= 1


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
