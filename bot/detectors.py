"""Pure, precompiled detection functions. No I/O, no Telegram objects here,
so they are trivially fast and unit-testable.
"""
from __future__ import annotations

import re
import time
import unicodedata
from collections import defaultdict, deque

# ---------------------------------------------------------------- normalizing
def _build_strip_table() -> dict[int, None]:
    """Every Unicode "format" character (Cf): zero-width spaces/joiners, bidi
    overrides and isolates (U+202A–202E, U+2066–2069), word joiners, soft
    hyphens, Arabic letter mark, tag characters (U+E0000–E007F)… They are
    invisible and are used to split words and links so filters miss them."""
    table = {cp: None for cp in range(0x10000) if unicodedata.category(chr(cp)) == "Cf"}
    table.update({cp: None for cp in range(0xE0000, 0xE0080)})
    table.update(dict.fromkeys(map(ord, "\u034f\u180e\u115f\u1160\u3164\uffa0"), None))  # fillers
    return table


_INVISIBLE = _build_strip_table()


def _char_class(codepoints) -> re.Pattern:
    """A regex character class from code points, compressed into ranges:
    scanning with it runs in C and is far cheaper than a per-character
    str.translate() dictionary lookup when there is nothing to change."""
    cps = sorted(set(codepoints))
    parts, i = [], 0
    while i < len(cps):
        j = i
        while j + 1 < len(cps) and cps[j + 1] == cps[j] + 1:
            j += 1
        lo, hi = re.escape(chr(cps[i])), re.escape(chr(cps[j]))
        parts.append(lo if i == j else f"{lo}-{hi}")
        i = j + 1
    return re.compile("[" + "".join(parts) + "]+")


_INVISIBLE_RE = _char_class(_INVISIBLE)
# Combining marks (accents, underlines, zalgo, Arabic harakat) stripped for detection.
_MARKS = re.compile("[" + "".join(
    re.escape(chr(cp)) for cp in range(0x300, 0x10000) if unicodedata.combining(chr(cp))) + "]")
# Letters from other scripts that look Latin ("gооgle.cоm" with Cyrillic о).
_CONFUSABLES = str.maketrans({
    "а": "a", "е": "e", "ё": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "к": "k", "і": "i",
    "ї": "i", "ј": "j", "ѕ": "s", "ԁ": "d", "һ": "h", "ԛ": "q", "ԝ": "w", "ӏ": "l", "ɑ": "a", "ɡ": "g",
    "ı": "i", "ȷ": "j", "α": "a", "ο": "o", "ι": "i", "κ": "k", "ν": "v", "ρ": "p", "υ": "u", "χ": "x",
    "ϲ": "c", "ϳ": "j", "օ": "o", "ս": "u", "ⅼ": "l", "ᴄ": "c", "ᴋ": "k", "ᴏ": "o", "ꮪ": "s",
    # found by fuzzing (tools/fuzz.py): Cyrillic/Greek/small-capital letters read as Latin
    "г": "r", "м": "m", "т": "t", "н": "h", "в": "b", "п": "n", "ш": "w", "ԍ": "g", "ε": "e", "ɛ": "e",
    "τ": "t", "η": "n", "β": "b", "ω": "w", "γ": "y", "ɩ": "i", "ʀ": "r", "ɪ": "i", "ɴ": "n", "ʜ": "h",
    "ᴛ": "t", "ᴍ": "m", "ᴇ": "e", "ᴀ": "a", "ʙ": "b", "ᴅ": "d", "ɢ": "g", "ʟ": "l", "ᴘ": "p", "ꜱ": "s",
    "ᴜ": "u", "ᴠ": "v", "ᴡ": "w", "ᴢ": "z", "ʏ": "y", "ɾ": "r", "ʋ": "v", "ɗ": "d", "ƅ": "b",
})
_CONFUSABLE_RE = _char_class(_CONFUSABLES)
_ARABIC_DIACRITICS = re.compile(r"[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")
_ARABIC_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ٲ": "ا", "ٳ": "ا", "ى": "ي", "ة": "ه",
                               "ؤ": "و", "ئ": "ي",
                               # Persian/Urdu/Kurdish shapes of the same letters (fuzzing found them as disguises)
                               "ە": "ه", "ۀ": "ه", "ہ": "ه", "ۃ": "ه", "ھ": "ه", "ک": "ك", "ڪ": "ك", "ی": "ي",
                               "ې": "ي", "ۍ": "ي", "ێ": "ي", "ٯ": "ق"})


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
# Digits and symbols used as letters ("k4sr4", "ka$ra").
_ARABIC_LETTER = re.compile(r"[\u0621-\u064a]")
_KASRA_DIGITS = str.maketrans({"4": "a", "@": "a", "3": "e", "1": "i", "0": "o", "5": "s", "$": "s", "7": "t"})


def normalize(text: str) -> str:
    """Detection form of a text: NFKC (ｆｕｌｌｗｉｄｔｈ / 𝐛𝐨𝐥𝐝 → plain), invisible
    format characters removed, combining marks removed, lowercased, and
    Latin look-alikes from other scripts mapped to Latin."""
    # NFKD (not NFKC) splits "á"/"أ" into letter + mark, so the mark can be dropped.
    # NFKD would turn the lunate sigmas "ϲ"/"Ϲ" (read as "c") into "σ": map them first.
    if "ϲ" in text or "Ϲ" in text:
        text = text.replace("ϲ", "c").replace("Ϲ", "c")
    t = _INVISIBLE_RE.sub("", unicodedata.normalize("NFKD", text))
    t = _MARKS.sub("", t).casefold()
    return t.translate(_CONFUSABLES) if _CONFUSABLE_RE.search(t) else t


def fold_arabic(normalized: str) -> str:
    """normalize_words() for text that already went through normalize()."""
    return _ARABIC_DIACRITICS.sub("", normalized).translate(_ARABIC_MAP)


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
    return kasra_in(normalize_words(text))


def kasra_in(norm: str) -> bool:
    """Whole-word match of "كسرة" and its disguises: separators inside the
    word (ك.س.ر.ة, كسـ،ـرة, k-s-r-a), spaced or line-split letters (ك س ر ة),
    repeated letters, mixed scripts, Arabic prefixes (الكسرة, والكسرات).
    Ordinary words that merely contain similar letters are never matched."""
    if not _HAS_K.search(norm):
        return False
    # Digits are letters in Latin words ("k4sr4") but separators in Arabic ones ("ك5س5ر5ة").
    words = [_LETTERS_ONLY.sub("", w if _ARABIC_LETTER.search(w) else w.translate(_KASRA_DIGITS))
             for w in norm.split()]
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
    # a crew name: "team hell", "تيم ...", "فريق ...", "جيش ..."
    re.compile(r"(?<![a-z])team\s+[a-z0-9_]{2,}|(?<!\w)(?:تيم|فريق|فرقه|جيش|عصابه)\s+\w+"),
    # hacking words (Arabic with or without the "al-" prefix)
    re.compile(r"(?<![a-z])hack(?:ed|er|ers|ing)?(?![a-z])|"
               r"(?<!\w)(?:ال)?(?:تهكير|اختراق|مخترق|هكر|هكرز|هاكر|هاكرز)(?!\w)|(?<!\w)تم\s+السيطره"),
    re.compile(r"(?<![a-z])(?:t\.me|telegram\.me)/|(?<!\w)@[a-z0-9_]{4,}"),
    re.compile(r"don.?t\s+play\s+with\s+us|(?<![a-z])owned(?![a-z])|(?<![a-z])by\s+@?[a-z0-9_]{3,}"),
    # a takeover claim about THIS channel/group ("تم اختراق القناة", "channel was hacked").
    # A news post about a hack elsewhere has the hacking word but rarely a crew + claim.
    re.compile(r"(?<!\w)تم\s+(?:ال)?(?:اختراق|تهكير|سحب|السيطره\s+علي)\s+(?:هذه\s+)?"
               r"(?:القناه|قناتكم|الكروب|كروبكم|المجموعه)(?!\w)|"
               r"(?<![a-z])(?:channel|group)\s+(?:has\s+been|was|is|got)\s+(?:hacked|owned|taken)"),
)


def contains_profanity(text: str) -> bool:
    return bool(_PROFANITY.search(normalize_words(text)))


def profanity_in(norm: str) -> bool:
    return bool(_PROFANITY.search(norm))


def raid_score(text: str) -> int:
    return raid_score_in(normalize_words(text))


def raid_score_in(n: str) -> int:
    """Signs of a raid ("كسرة") post: insults, a team name, hacking words,
    a Telegram handle/link, typical taunts. 3+ is treated as a raid — but
    only with a strong signal (insults or hacking words): "Join our team at
    t.me/x by @admin" is an ordinary post, not a raid."""
    profane = bool(_PROFANITY.search(n))
    markers = [bool(r.search(n)) for r in _RAID_MARKERS]
    if not (profane or markers[1]):  # markers[1] = hacking words
        return min(2, sum(markers))
    return (2 if profane else 0) + sum(markers)


# ---------------------------------------------------------------------- links
_COMMON_TLDS = (
    "com|net|org|io|ai|me|co|info|biz|xyz|app|dev|site|online|store|shop|link|live|top|"
    "tv|cc|ws|gg|ly|to|ru|uk|us|de|fr|iq|sa|ae|eg|tr|ir|in|cn|news|click|pro|club|vip|win"
)
# Obfuscated dots: "x dot com", "x[.]com", "x(dot)com", "x نقطة com", "x,com", "x۔com"
# (?<!\s) before a leading \s*: without it, a long run of spaces is rescanned
# from every position (quadratic: a 5 000-space post took 330 ms, found by fuzzing).
_OBFUSCATED_DOT = re.compile(
    r"(?<!\s)\s*(?:[\[\(\{<]\s*(?:\.|dot|نقطه|نقطة)\s*[\]\)\}>]|\s(?:dot|نقطه|نقطة)\s)\s*"
    r"|[。．｡․۔·•∙]"
)
_COMMA_DOT = re.compile(r"(?<=\w)\s*[,،]\s*(?=(?:" + _COMMON_TLDS + r")\b)")
_SPACED_DOT = re.compile(r"[\w-](?:\s+\.\s*|\s*\.\s+)(?:" + _COMMON_TLDS + r")\b")

# The strict rule requested: ANY "<something>.<2+ latin letters>" is a link
# (k.com, k.xx, abc.qwe, موقع.com, file.txt). Digits-only endings (3.14) are not.
# Equivalent to "label(.label)*.tld" but linear-time: one label character
# right before a dot followed by 2+ Latin letters is enough to call it a link.
_ANY_DOMAIN = re.compile(r"[\w-]\.[a-z]{2,}")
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
_PHONE = re.compile(r"(?<!\w)(?:\+|00)?\(?\d[\d\s\-()]{5,24}\d(?!\w)")


_NUMERIC_RANGE = re.compile(r"\d{2,}\s*-\s*\d{2,}")


def contains_phone(text: str) -> bool:
    """A phone number starts with +, 00 or 0, or is a long digit run.
    Dates (2026-12-15) and ranges (25000-30000) are not phone numbers."""
    for m in _PHONE.finditer(text):
        cand = m.group().strip()
        n = sum(c.isdigit() for c in cand)
        if not 7 <= n <= 15:
            continue
        if cand[0] in "+0(" or unicodedata.digit(cand[0], -1) == 0:
            return True
        if n >= 10 and not _NUMERIC_RANGE.fullmatch(cand):
            return True
    return False


# -------------------------------------------------------------------- english
_LATIN = re.compile(r"[a-z]")


def contains_english(text: str) -> bool:
    """`text` must already be normalize()d (lowercased, NFKC)."""
    return bool(_LATIN.search(text))


# ----------------------------------------------------------------- scripts
SCRIPTS = {
    "block_cyrillic": re.compile(r"[\u0400-\u04ff\u0500-\u052f]"),
    "block_cjk": re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]"),
    "block_hebrew": re.compile(r"[\u0590-\u05ff]"),
    "block_indic": re.compile(r"[\u0900-\u0dff]"),
}
# "Zalgo" text: stacks of combining marks used to break filters and layouts.
# Arabic diacritics (U+064B–U+0652) are deliberately not in this range.
_ZALGO = re.compile(r"[\u0300-\u036f\u0483-\u0489\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f]{3,}")


def contains_zalgo(raw: str) -> bool:
    return bool(_ZALGO.search(raw))


_EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u3030\u303D\u3297\u3299\U0001F1E6-\U0001F1FF]"
)


def count_emoji(raw: str) -> int:
    return len(_EMOJI.findall(raw))


# ----------------------------------------------------------- mentions/hashtags
_MENTION = re.compile(r"@\w{4,32}")
_USERNAME = re.compile(r"(?<![\w@])@[a-z][a-z0-9_]{3,31}")


def contains_username(text: str) -> bool:
    """`text` must be normalize()d. A public @username (channel/bot/user promotion)."""
    return bool(_USERNAME.search(text))
_HASHTAG = re.compile(r"#\w+")


def count_mentions(text: str) -> int:
    return len(_MENTION.findall(text))


def count_hashtags(text: str) -> int:
    return len(_HASHTAG.findall(text))


# ------------------------------------------------------------ forbidden words
_WORD = re.compile(r"\w+")


class _Automaton:
    """Aho-Corasick: every pattern is found in ONE pass over the input,
    whatever the number of patterns (tens of thousands are fine)."""

    __slots__ = ("_goto", "_fail", "_out")

    def __init__(self, patterns: dict[tuple, str]):
        goto: list[dict] = [{}]
        out: list[str | None] = [None]
        for seq, label in patterns.items():
            node = 0
            for sym in seq:
                nxt = goto[node].get(sym)
                if nxt is None:
                    nxt = len(goto)
                    goto[node][sym] = nxt
                    goto.append({})
                    out.append(None)
                node = nxt
            out[node] = out[node] or label
        fail = [0] * len(goto)
        queue = list(goto[0].values())
        for node in queue:  # breadth-first: parents get their fail link first
            for sym, child in goto[node].items():
                f = fail[node]
                while f and sym not in goto[f]:
                    f = fail[f]
                fail[child] = goto[f].get(sym, 0) if goto[f].get(sym, 0) != child else 0
                if out[child] is None:
                    out[child] = out[fail[child]]  # a shorter pattern ending here
                queue.append(child)
        self._goto, self._fail, self._out = goto, fail, out

    def find(self, seq) -> str | None:
        goto, fail, out = self._goto, self._fail, self._out
        state = 0
        for sym in seq:
            while state and sym not in goto[state]:
                state = fail[state]
            state = goto[state].get(sym, 0)
            if out[state] is not None:
                return out[state]
        return None


class WordMatcher:
    """Forbidden words and phrases, matched in a single pass.

    Plain words/phrases: an Aho-Corasick automaton over WORDS (so matches are
    whole words: "كس" never fires inside "كسرت"). Entries containing symbols
    ("+18", "don't …"): a second automaton over characters. Cost depends on
    the post's length only, not on how many words are banned. Case, diacritic
    and disguise insensitive (input is normalize_words() text)."""

    __slots__ = ("_words", "_chars", "_n")

    def __init__(self, words: list[str]):
        phrases: dict[tuple, str] = {}
        subs: dict[tuple, str] = {}
        for w in words:
            n = " ".join(normalize_words(w).split())
            if not n:
                continue
            if any(not (c.isalnum() or c.isspace()) for c in n):
                subs.setdefault(tuple(n), w)
            else:
                phrases.setdefault(tuple(n.split(" ")), w)
        self._n = len(phrases) + len(subs)
        self._words = _Automaton(phrases) if phrases else None
        self._chars = _Automaton(subs) if subs else None

    def find(self, normalized_words_text: str) -> str | None:
        if self._words is not None:
            hit = self._words.find(_WORD.findall(normalized_words_text))
            if hit is not None:
                return hit
        if self._chars is not None:
            return self._chars.find(normalized_words_text)
        return None

    def __len__(self) -> int:
        return self._n


_NON_LETTER = re.compile(r"[\W\d_]+")


# Emoji, pictographs and decorative symbols (put between words to break
# phrase detection: "اختراق ✨ القناة") and variation selectors.
_SYMBOLS_RE = _char_class([cp for cp in range(0x2000, 0x10000) if unicodedata.category(chr(cp)) in ("So", "Sk", "Co")]
                          + list(range(0x1F000, 0x1FB00)) + list(range(0xFE00, 0xFE10)))
# One separator between two word characters: "t.m,e" "e|x|am" "ا/خ/ت" "اخ+تك" "h-a-c-k".
_INWORD_SEP = re.compile(r"(?<=\w)[,|+*·،؛~\-\\/'\"`^!;_]+(?=\w)")
# A dot between ARABIC letters is never a link (a domain ends in Latin letters).
_ARABIC_DOT = re.compile(r"(?<=[\u0621-\u064a])[.]+(?=[\u0621-\u064a])")
# Separators glued to a dot inside a word: "t،.m" "e|.c" (spaces are never removed:
# "hello. world" must stay two words).
_DOT_SEP = re.compile(r"(?<=\w)[,|+*·،؛~\-\\/'\"`^!;_]*\.[,|+*·،؛~\-\\/'\"`^!;_]*(?=\w)")
# Leftover separators (at a word's edge: "اختراق/ القناة/") become spaces.
_LOOSE_SEP = re.compile(r"[,|+*·،؛~\-\\/'\"`^!;_]+")
# Three or more single letters split by spaces or dots: "h a c k e d", "k  a  s  r  a", "h.a.c.k".
_SPELLED = re.compile(r"(?<![\w.])\w(?:[ .]+\w){2,}(?![\w.])")
_SPACES = re.compile(r"\s+")
# A dot after an Arabic word, before a space: "كس. اختك".
_ARABIC_END_DOT = re.compile(r"(?<=[\u0621-\u064a])\.+(?=\s|$)")
# Digits used as Latin letters inside a Latin word: "c0m", "fac3book" (not "2.5m").
_LEET = re.compile(r"(?<=[a-z])[03457](?=[a-z])")
_LEET_MAP = str.maketrans("03457", "oeast")
# English chopped into fragments: "ha ck e d b y te am h e ll".
_FRAGMENTS = re.compile(r"(?<![a-z])[a-z]{1,4}(?:[ .]+[a-z]{1,4}){3,}(?![a-z])")
_RAID_WORDS = re.compile(r"(hacked|hacker|hacking|owned|team)")


def _join_fragments(m: re.Match) -> str:
    parts = re.split(r"[ .]+", m.group())
    if sum(len(p) <= 2 for p in parts) * 2 < len(parts):
        return m.group()  # ordinary short words, not a chopped-up word
    return " " + _RAID_WORDS.sub(r" \1 ", "".join(parts)).replace(" hacked by", " hacked by") + " "


_AR_FRAGMENTS = re.compile(r"(?<![\u0621-\u064a])[\u0621-\u064a]{1,2}(?:\s+[\u0621-\u064a]{1,2}){2,}(?![\u0621-\u064a])")


def _join_ar_fragments(m: re.Match) -> str:
    parts = m.group().split()
    if sum(len(p) == 1 for p in parts) * 2 < len(parts):
        return m.group()  # "يا ما في": ordinary short words
    return "".join(parts)


def compact(text: str) -> str:
    """A second view of a normalized text with the usual "split it so the
    filter misses it" tricks undone: emoji between words removed, separators
    inside words removed, spelled-out letters joined. Used in addition to
    (never instead of) the normal view."""
    t = _SYMBOLS_RE.sub(" ", text)
    t = _ARABIC_DOT.sub("", _INWORD_SEP.sub("", _DOT_SEP.sub(".", t)))
    t = _LOOSE_SEP.sub(" ", _ARABIC_END_DOT.sub(" ", t))
    t = _LEET.sub(lambda m: m.group().translate(_LEET_MAP), t)
    t = _SPELLED.sub(lambda m: m.group().replace(" ", "").replace(".", ""), t)
    t = _FRAGMENTS.sub(_join_fragments, t)
    t = _AR_FRAGMENTS.sub(_join_ar_fragments, t)
    return _SPACES.sub(" ", t).strip()


def skeleton(folded: str) -> str:
    """Letters only (normalized, folded text): the identity of a text
    regardless of spacing, punctuation, digits, emoji and decoration."""
    return _NON_LETTER.sub("", folded)


# --------------------------------------------------------- raid samples
_STOP = frozenset("""
في من على الى إلى عن مع هذا هذه ذلك تلك هو هي هم انت انا نحن كان كانت يكون لا ما لم لن قد كل او أو ثم بعد قبل
عند حتى اذا إذا الذي التي الذين هناك هنا ايضا أيضا جدا شي شيء يا و ف ب ل ك ال اللي هاي هذي شنو ليش وين
the a an and or of to in on at for with is are was were be this that it you we they i he she by from as not
""".split())


def _tokens(folded: str) -> frozenset[str]:
    return frozenset(w for w in _WORD.findall(folded) if len(w) > 1 and w not in _STOP and not w.isdigit())


class SampleMatcher:
    """Learned raid posts. A new post is "similar" when it shares at least 5
    distinctive words with a sample and those cover >= threshold of the
    smaller of the two (overlap coefficient). Rewording a few words, adding
    text around it, or reordering lines does not escape it."""

    __slots__ = ("_samples",)

    def __init__(self, samples: list[str]):
        self._samples: list[tuple[frozenset[str], str]] = []
        for text in samples:
            toks = _tokens(normalize_words(text))
            if len(toks) >= 5:
                self._samples.append((toks, text[:80]))

    def find(self, folded: str, threshold: float) -> tuple[float, str] | None:
        if not self._samples:
            return None
        toks = _tokens(folded)
        if len(toks) < 5:
            return None
        best: tuple[float, str] | None = None
        for sample, label in self._samples:
            shared = len(toks & sample)
            if shared < 5:
                continue
            score = shared / min(len(toks), len(sample))
            if score >= threshold and (best is None or score > best[0]):
                best = (score, label)
        return best

    def __len__(self) -> int:
        return len(self._samples)


# ------------------------------------------------------ flood and duplicates
class RateTracker:
    """In-memory sliding windows per (author). Nothing here needs to survive
    a restart, so it never touches the database."""

    def __init__(self) -> None:
        self._posts: dict[object, deque] = defaultdict(deque)  # (ts, message_id)
        self._content: dict[object, deque] = defaultdict(deque)  # (ts, signature)
        self._albums: dict[object, float] = {}  # album key -> first seen

    def album_seen(self, key: object) -> bool:
        """True for the 2nd..Nth item of an album: an album counts as ONE
        post for flood and duplicate detection."""
        now = time.monotonic()
        if key in self._albums and now - self._albums[key] < 120:
            return True
        self._albums[key] = now
        return False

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
        self._albums = {k: v for k, v in self._albums.items() if now - v < 120}
        for store in (self._posts, self._content):
            for key in [k for k, dq in store.items() if not dq or now - dq[-1][0] > 3600]:
                del store[key]
