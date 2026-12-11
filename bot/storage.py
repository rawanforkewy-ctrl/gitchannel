"""State + persistence.

Everything the hot path reads (settings, admins, signatures, forbidden words,
stats) lives in memory. SQLite is only written to, through a background
queue that batches writes into one transaction, so handling a post never
waits on disk.
"""
from __future__ import annotations

import asyncio
import copy
import json
import logging
import sqlite3
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

from .constants import DEFAULT_RIGHTS, DEFAULT_SETTINGS, STAT_KEYS, TELEGRAM_RIGHTS
from .detectors import SampleMatcher, WordMatcher, normalize, skeleton

log = logging.getLogger(__name__)

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
PRAGMA temp_store=MEMORY;
CREATE TABLE IF NOT EXISTS meta      (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS channels  (chat_id INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS admins    (user_id INTEGER PRIMARY KEY, name TEXT, rights TEXT NOT NULL,
                                      restricted INTEGER NOT NULL DEFAULT 0, added_by INTEGER, added_at REAL,
                                      protection_exempt INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS signatures(signature TEXT PRIMARY KEY, user_id INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS words     (word TEXT PRIMARY KEY, added_by INTEGER, added_at REAL);
CREATE TABLE IF NOT EXISTS stats     (key TEXT PRIMARY KEY, value INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS violations(id INTEGER PRIMARY KEY, ts REAL, author_id INTEGER, author TEXT,
                                      violation TEXT, content TEXT, action TEXT);
CREATE TABLE IF NOT EXISTS audit     (id INTEGER PRIMARY KEY, ts REAL, actor_id INTEGER, action TEXT,
                                      target_id INTEGER, ok INTEGER, details TEXT);
CREATE TABLE IF NOT EXISTS co_owners (user_id INTEGER PRIMARY KEY, name TEXT, added_by INTEGER, added_at REAL);
CREATE TABLE IF NOT EXISTS prefs     (user_id INTEGER PRIMARY KEY, lang TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS posts     (chat_id INTEGER NOT NULL, message_id INTEGER NOT NULL, fp TEXT NOT NULL,
                                      media TEXT, ts REAL NOT NULL, archive_id INTEGER,
                                      PRIMARY KEY (chat_id, message_id));
CREATE TABLE IF NOT EXISTS samples   (id INTEGER PRIMARY KEY, text TEXT NOT NULL, added_by INTEGER, ts REAL);
CREATE TABLE IF NOT EXISTS feedback  (id INTEGER PRIMARY KEY, ts REAL, code TEXT NOT NULL, good INTEGER NOT NULL,
                                      by INTEGER);
CREATE TABLE IF NOT EXISTS media_marks(fuid TEXT PRIMARY KEY, hash INTEGER, bad INTEGER NOT NULL, by INTEGER,
                                      ts REAL);
CREATE INDEX IF NOT EXISTS posts_ts ON posts(ts);
CREATE INDEX IF NOT EXISTS violations_author ON violations(author_id);
"""
BACKUP_VERSION = 2
POST_RETENTION_DAYS = 90
# A real raid post (shared by the owner) so similar mutated copies are caught from day one.
BUILTIN_RAID_SAMPLES = (
    "ذكرى ستخلد وتكتب في أعماق كس أمكم بكسرة من العظماء - Team Hell - "
    "Here, this is the game don't play with us - https://t.me/darkhell18",
)
LOG_RETENTION_ROWS = 50_000
MEDIA_MARKS_MAX = 20_000
OK, PORN, RAID = 0, 1, 2  # media_marks.bad labels
AUTO_SAMPLES_MAX = 500
_U64 = (1 << 64) - 1


def _signed(h: int) -> int:  # SQLite integers are signed 64-bit
    return h - (1 << 64) if h >= 1 << 63 else h


@dataclass(slots=True)
class Admin:
    user_id: int
    name: str = ""
    rights: dict = field(default_factory=lambda: dict(DEFAULT_RIGHTS))
    restricted: bool = False
    added_by: int | None = None
    added_at: float = 0.0
    protection_exempt: bool = False


class Store:
    def __init__(self, path: Path):
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.executescript(SCHEMA)
        if "chat_id" not in {row[1] for row in self._conn.execute("PRAGMA table_info(violations)")}:
            self._conn.execute("ALTER TABLE violations ADD COLUMN chat_id INTEGER")
        admin_columns = {row[1] for row in self._conn.execute("PRAGMA table_info(admins)")}
        if "protection_exempt" not in admin_columns:
            self._conn.execute(
                "ALTER TABLE admins ADD COLUMN protection_exempt INTEGER NOT NULL DEFAULT 0"
            )
        # Separate connection for the rare panel reads, so they never share a
        # handle with the writer thread.
        self._ro = sqlite3.connect(path, check_same_thread=False)
        self._queue: asyncio.Queue[tuple[str, tuple]] | None = None
        self._writer: asyncio.Task | None = None

        meta = dict(self._conn.execute("SELECT key, value FROM meta"))
        self._meta_cache: dict[str, str] = {}
        self.settings: dict = copy.deepcopy(DEFAULT_SETTINGS)
        saved = json.loads(meta.get("settings", "{}"))
        flags = dict(self.settings["flags"], **saved.pop("flags", {}))
        self.settings.update(saved)
        self.settings["flags"] = flags
        self.bound_channel: int | None = int(meta["channel_id"]) if "channel_id" in meta else None
        self.channels: set[int] = {chat_id for (chat_id,) in self._conn.execute("SELECT chat_id FROM channels")}
        self.channel_registry_initialized = "channel_registry_initialized" in meta
        if self.channels:
            self.channel_registry_initialized = True
        if self.bound_channel is not None:
            self.channels.add(self.bound_channel)
            self.channel_registry_initialized = True
            self._conn.execute("INSERT OR IGNORE INTO channels VALUES (?)", (self.bound_channel,))
        if self.channel_registry_initialized and "channel_registry_initialized" not in meta:
            self._conn.execute("INSERT OR REPLACE INTO meta VALUES ('channel_registry_initialized', '1')")

        self.admins: dict[int, Admin] = {}
        for uid, name, rights, restricted, added_by, added_at, protection_exempt in self._conn.execute(
            "SELECT user_id, name, rights, restricted, added_by, added_at, protection_exempt FROM admins"
        ):
            merged = dict(DEFAULT_RIGHTS)
            merged.update({k: v for k, v in json.loads(rights).items() if k in TELEGRAM_RIGHTS})
            self.admins[uid] = Admin(
                uid, name or "", merged, bool(restricted), added_by, added_at or 0, bool(protection_exempt)
            )

        self.signatures: dict[str, int] = {
            normalize(sig).strip(): uid for sig, uid in self._conn.execute("SELECT signature, user_id FROM signatures")
        }
        self.words: list[str] = [w for (w,) in self._conn.execute("SELECT word FROM words ORDER BY word")]
        self.matcher = WordMatcher(self.words)
        self.sample_texts: list[str] = [t for (t,) in self._conn.execute("SELECT text FROM samples ORDER BY id")]
        if not self.sample_texts and "samples_seeded" not in meta:
            for text in BUILTIN_RAID_SAMPLES:
                self._conn.execute("INSERT INTO samples (text, added_by, ts) VALUES (?,?,?)", (text, 0, time.time()))
            self._conn.execute("INSERT OR REPLACE INTO meta VALUES ('samples_seeded', '1')")
            self.sample_texts = list(BUILTIN_RAID_SAMPLES)
        self.samples = SampleMatcher(self.sample_texts)
        self.sample_keys = self._keys(self.sample_texts)
        self.stats: dict[str, int] = dict.fromkeys(STAT_KEYS, 0)
        self.stats.update(dict(self._conn.execute("SELECT key, value FROM stats")))

        # Pictures judged by owners (or by the NSFW models with near certainty):
        # file ids for instant decisions, picture fingerprints for re-uploads.
        # Raid fingerprints: pictures/videos/stickers of known raid posts.
        self.media_bad: set[str] = set()
        self.media_ok: set[str] = set()
        self.media_raid: set[str] = set()
        self.hash_bad: list[int] = []
        self.hash_ok: list[int] = []
        self.hash_raid: list[int] = []
        sets = {OK: (self.media_ok, self.hash_ok), PORN: (self.media_bad, self.hash_bad),
                RAID: (self.media_raid, self.hash_raid)}
        for fuid, h, label in self._conn.execute("SELECT fuid, hash, bad FROM media_marks ORDER BY ts"):
            ids, hashes = sets.get(label, sets[PORN])
            ids.add(fuid)
            if h is not None:
                hashes.append(h & _U64)

        self.co_owners: dict[int, str] = dict(self._conn.execute("SELECT user_id, name FROM co_owners"))
        self.langs: dict[int, str] = dict(self._conn.execute("SELECT user_id, lang FROM prefs"))
        # Old single global counter -> per-channel counters.
        self.settings.pop("emergency_counter", None)
        if str(self.settings.get("alert_template", "")).startswith("🚨 Security Alert"):
            self.settings["alert_template"] = ""  # old built-in default -> language-aware default
        if not isinstance(self.settings.get("emergency_counters"), dict):
            self.settings["emergency_counters"] = {}
        if "v5_defaults" not in meta:  # v5: text reading covers every media type and is on by default
            if "settings" in meta:  # an existing install: switch it on once (fresh installs have it by default)
                self.settings["flags"]["ocr_images"] = True
                self._conn.execute("INSERT OR REPLACE INTO meta VALUES ('settings', ?)", (json.dumps(self.settings),))
            self._conn.execute("INSERT OR REPLACE INTO meta VALUES ('v5_defaults', '1')")
        if not isinstance(self.settings.get("observe"), list):
            self.settings["observe"] = []
        self.settings["observe"] = [k for k in self.settings["observe"] if k in DEFAULT_SETTINGS["flags"]]
        self.settings["flags"] = {k: v for k, v in self.settings["flags"].items() if k in DEFAULT_SETTINGS["flags"]}

        # message_id -> (text, media signature) for edit detection; bounded.
        self.recent_posts: OrderedDict[tuple[int, int], tuple[str, str | None]] = OrderedDict()  # hot cache of `posts`

    # ------------------------------------------------------------ write queue
    async def start(self) -> None:
        self._queue = asyncio.Queue()
        self._writer = asyncio.create_task(self._write_loop(), name="db-writer")

    async def close(self) -> None:
        if self._queue is not None:
            await self._queue.join()
        if self._writer:
            self._writer.cancel()
        self._ro.close()
        self._conn.close()

    def _w(self, sql: str, params: tuple = ()) -> None:
        if self._queue is None:  # before start() (seeding, tests): write directly
            self._conn.execute(sql, params)
        else:
            self._queue.put_nowait((sql, params))

    async def _write_loop(self) -> None:
        assert self._queue is not None
        while True:
            batch = [await self._queue.get()]
            while not self._queue.empty():
                batch.append(self._queue.get_nowait())
            try:
                await asyncio.to_thread(self._commit, batch)
            except Exception:
                log.exception("DB write batch failed (%d statements)", len(batch))
            finally:
                for _ in batch:
                    self._queue.task_done()

    def _commit(self, batch: list[tuple[str, tuple]]) -> None:
        with self._conn:  # one transaction for the whole batch
            self._conn.execute("BEGIN")
            for sql, params in batch:
                self._conn.execute(sql, params)

    # --------------------------------------------------------------- settings
    def save_settings(self) -> None:
        self._w("INSERT OR REPLACE INTO meta VALUES ('settings', ?)", (json.dumps(self.settings),))

    def set(self, key: str, value) -> None:
        self.settings[key] = value
        self.save_settings()

    def toggle_flag(self, flag: str) -> bool:
        self.settings["flags"][flag] = new = not self.settings["flags"].get(flag, False)
        self._unobserve(flag)
        self.save_settings()
        return new

    def rule_state(self, flag: str) -> str:
        """"on" (deletes), "observe" (reports only) or "off"."""
        if not self.settings["flags"].get(flag):
            return "off"
        return "observe" if flag in self.settings["observe"] else "on"

    def cycle_rule(self, flag: str) -> str:
        """on -> observe -> off -> on. Returns the new state."""
        state = self.rule_state(flag)
        if state == "on":
            self.settings["observe"] = [*self.settings["observe"], flag]
        elif state == "observe":
            self.settings["flags"][flag] = False
            self._unobserve(flag)
        else:
            self.settings["flags"][flag] = True
        self.save_settings()
        return self.rule_state(flag)

    def _unobserve(self, flag: str) -> None:
        if flag in self.settings["observe"]:
            self.settings["observe"] = [k for k in self.settings["observe"] if k != flag]

    def bind_channel(self, chat_id: int) -> None:
        self.add_channel(chat_id)
        if self.bound_channel is None:
            self.bound_channel = chat_id
            self._w("INSERT OR REPLACE INTO meta VALUES ('channel_id', ?)", (str(chat_id),))

    def add_channel(self, chat_id: int) -> bool:
        added = chat_id not in self.channels
        self.channels.add(chat_id)
        if not self.channel_registry_initialized:
            self.channel_registry_initialized = True
            self._w("INSERT OR REPLACE INTO meta VALUES ('channel_registry_initialized', '1')")
        if added:
            self._w("INSERT OR IGNORE INTO channels VALUES (?)", (chat_id,))
        return added

    def remove_channel(self, chat_id: int) -> None:
        self.channels.discard(chat_id)
        self._w("DELETE FROM channels WHERE chat_id=?", (chat_id,))
        if self.bound_channel == chat_id:
            self.bound_channel = min(self.channels) if self.channels else None
            if self.bound_channel is None:
                self._w("DELETE FROM meta WHERE key='channel_id'")
            else:
                self._w("INSERT OR REPLACE INTO meta VALUES ('channel_id', ?)", (str(self.bound_channel),))

    # ----------------------------------------------------------------- admins
    def save_admin(self, a: Admin) -> None:
        self.admins[a.user_id] = a
        self._w(
            "INSERT OR REPLACE INTO admins VALUES (?,?,?,?,?,?,?)",
            (a.user_id, a.name, json.dumps(a.rights), int(a.restricted), a.added_by, a.added_at,
             int(a.protection_exempt)),
        )

    def remove_admin(self, user_id: int) -> None:
        self.admins.pop(user_id, None)
        self._w("DELETE FROM admins WHERE user_id=?", (user_id,))

    def set_signature(self, signature: str, user_id: int) -> None:
        key = normalize(signature).strip()
        self.signatures[key] = user_id
        self._w("INSERT OR REPLACE INTO signatures VALUES (?,?)", (key, user_id))

    def remove_signatures_of(self, user_id: int) -> None:
        for key in [k for k, v in self.signatures.items() if v == user_id]:
            del self.signatures[key]
        self._w("DELETE FROM signatures WHERE user_id=?", (user_id,))

    # ------------------------------------------------------------------ words
    def add_words(self, words: list[str], by: int) -> int:
        existing = set(self.words)
        fresh = []
        for w in words:
            w = " ".join(w.strip().lower().split())
            if w and w not in existing:
                existing.add(w)
                fresh.append(w)
                self._w("INSERT OR IGNORE INTO words VALUES (?,?,?)", (w, by, time.time()))
        if fresh:
            self.words = sorted(existing)
            self.matcher = WordMatcher(self.words)
        return len(fresh)

    def remove_words(self, words: list[str]) -> int:
        targets = {" ".join(w.strip().lower().split()) for w in words}
        before = len(self.words)
        self.words = [w for w in self.words if w not in targets]
        for w in targets:
            self._w("DELETE FROM words WHERE word=?", (w,))
        self.matcher = WordMatcher(self.words)
        return before - len(self.words)

    # ------------------------------------------------------------ logs/stats
    def bump(self, key: str, n: int = 1) -> None:
        self.stats[key] = self.stats.get(key, 0) + n
        self._w(
            "INSERT INTO stats VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=value+excluded.value", (key, n)
        )

    def log_violation(self, author_id: int | None, author: str, violation: str, content: str, action: str,
                      chat_id: int | None = None) -> None:
        self._w(
            "INSERT INTO violations (ts, author_id, author, violation, content, action, chat_id) "
            "VALUES (?,?,?,?,?,?,?)",
            (time.time(), author_id, author, violation, content[:1000], action, chat_id),
        )

    def violations_since(self, ts: float) -> list[tuple]:
        return self._ro.execute("SELECT violation, chat_id FROM violations WHERE ts >= ?", (ts,)).fetchall()

    def meta_get(self, key: str) -> str | None:
        if key in self._meta_cache:
            return self._meta_cache[key]
        row = self._ro.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def meta_set(self, key: str, value: str) -> None:
        self._meta_cache[key] = value
        self._w("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, value))

    def per_channel_counts(self) -> list[tuple[int, int]]:
        return self._ro.execute(
            "SELECT chat_id, COUNT(*) FROM violations WHERE chat_id IS NOT NULL GROUP BY chat_id ORDER BY 2 DESC"
        ).fetchall()

    # ---------------------------------------------------- feedback & media
    def add_feedback(self, code: str, good: bool, by: int) -> None:
        self._w("INSERT INTO feedback (ts, code, good, by) VALUES (?,?,?,?)", (time.time(), code, int(good), by))

    def feedback_stats(self) -> list[tuple[str, int, int]]:
        """[(verdict code, correct, mistakes)], most judged first."""
        return self._ro.execute("SELECT code, SUM(good), SUM(1 - good) FROM feedback GROUP BY code "
                                "ORDER BY COUNT(*) DESC").fetchall()

    def mark_media(self, fuid: str, h: int | None, bad: bool, by: int) -> None:
        """Remember a picture as porn (bad) or as a confirmed false alarm."""
        bad = bool(bad)
        add, drop = (self.media_bad, self.media_ok) if bad else (self.media_ok, self.media_bad)
        add.add(fuid)
        drop.discard(fuid)
        if h is not None:
            h &= _U64
            keep, other = (self.hash_bad, self.hash_ok) if bad else (self.hash_ok, self.hash_bad)
            other[:] = [x for x in other if x != h]
            if h not in keep:
                keep.append(h)
        self._w("INSERT OR REPLACE INTO media_marks VALUES (?,?,?,?,?)",
                (fuid, None if h is None else _signed(h), int(bad), by, time.time()))

    def clear_media_marks(self, label: int) -> int:
        """label: OK, PORN or RAID (True/False still mean PORN/OK)."""
        label = int(label)
        if label == RAID:
            n = len(self.media_raid)
            self.media_raid, self.hash_raid = set(), []
        elif label == PORN:
            n = len(self.media_bad)
            self.media_bad, self.hash_bad = set(), []
        else:
            n = len(self.media_ok)
            self.media_ok, self.hash_ok = set(), []
        self._w("DELETE FROM media_marks WHERE bad=?", (label,))
        return n

    def mark_raid(self, fuid: str, h: int | None, by: int) -> None:
        """Remember a picture/video/sticker of a raid post: posting it again is
        caught instantly, even re-uploaded in another size or quality."""
        self.media_raid.add(fuid)
        if h is not None:
            h &= _U64
            if h not in self.hash_raid:
                self.hash_raid.append(h)
        self._w("INSERT OR REPLACE INTO media_marks VALUES (?,?,?,?,?)",
                (fuid, None if h is None else _signed(h), RAID, by, time.time()))

    def unmark_raid(self, fuid: str, h: int | None) -> None:
        self.media_raid.discard(fuid)
        if h is not None:
            h &= _U64
            self.hash_raid[:] = [x for x in self.hash_raid if x != h]
        self._w("DELETE FROM media_marks WHERE fuid=? AND bad=?", (fuid, RAID))

    # ------------------------------------------------------- owners & prefs
    def add_co_owner(self, user_id: int, name: str, by: int) -> None:
        self.co_owners[user_id] = name
        self._w("INSERT OR REPLACE INTO co_owners VALUES (?,?,?,?)", (user_id, name, by, time.time()))

    def remove_co_owner(self, user_id: int) -> bool:
        existed = self.co_owners.pop(user_id, None) is not None
        self._w("DELETE FROM co_owners WHERE user_id=?", (user_id,))
        return existed

    def lang(self, user_id: int | None) -> str:
        return self.langs.get(user_id, "ar") if user_id else "ar"

    def set_lang(self, user_id: int, lang: str) -> None:
        self.langs[user_id] = lang
        self._w("INSERT OR REPLACE INTO prefs VALUES (?,?)", (user_id, lang))

    # --------------------------------------------------------------- backup
    def export_backup(self) -> dict:
        sigs: dict[int, list[str]] = {}
        for sig, uid in self.signatures.items():
            sigs.setdefault(uid, []).append(sig)
        return {
            "version": BACKUP_VERSION,
            "created": time.time(),
            "settings": self.settings,
            "channels": sorted(self.channels),
            "co_owners": [{"user_id": u, "name": n} for u, n in self.co_owners.items()],
            "admins": [
                {"user_id": a.user_id, "name": a.name, "rights": a.rights, "restricted": a.restricted,
                 "protection_exempt": a.protection_exempt, "signatures": sigs.get(a.user_id, [])}
                for a in self.admins.values()
            ],
            "words": self.words,
        }

    def import_backup(self, data: dict, by: int) -> tuple[int, int, int]:
        if not isinstance(data, dict) or data.get("version") != BACKUP_VERSION:
            raise ValueError("not a backup")
        s = data["settings"]
        flags = {k: bool(v) for k, v in s.get("flags", {}).items() if k in DEFAULT_SETTINGS["flags"]}
        for k, v in s.items():
            if k == "flags" or k not in DEFAULT_SETTINGS:
                continue
            if k in ("alert_chat_id", "quiet_hours"):
                if v is None or isinstance(v, (int, list)):
                    self.settings[k] = v
            elif type(v) is type(DEFAULT_SETTINGS[k]):
                self.settings[k] = v
        self.settings["flags"].update(flags)
        self.settings["observe"] = [k for k in self.settings["observe"] if k in DEFAULT_SETTINGS["flags"]]
        if self.settings["nsfw_level"] not in ("strict", "balanced", "relaxed"):
            self.settings["nsfw_level"] = DEFAULT_SETTINGS["nsfw_level"]
        self.save_settings()
        for chat_id in data.get("channels", []):
            self.add_channel(int(chat_id))
        for o in data.get("co_owners", []):
            self.add_co_owner(int(o["user_id"]), str(o.get("name", "")), by)
        for a in data.get("admins", []):
            rights = dict(DEFAULT_RIGHTS)
            rights.update({k: bool(v) for k, v in a.get("rights", {}).items() if k in TELEGRAM_RIGHTS})
            self.save_admin(Admin(int(a["user_id"]), str(a.get("name", "")), rights, bool(a.get("restricted")),
                                  by, time.time(), bool(a.get("protection_exempt"))))
            for sig in a.get("signatures", []):
                self.set_signature(str(sig), int(a["user_id"]))
        self.add_words([str(w) for w in data.get("words", [])], by)
        return len(data.get("admins", [])), len(self.words), len(data.get("co_owners", []))

    def audit(self, actor_id: int, action: str, target_id: int | None = None,
              ok: bool | None = None, details: str = "") -> None:
        self._w(
            "INSERT INTO audit (ts, actor_id, action, target_id, ok, details) VALUES (?,?,?,?,?,?)",
            (time.time(), actor_id, action, target_id, None if ok is None else int(ok), details[:1000]),
        )

    def recent(self, table: str, limit: int = 15) -> list[tuple]:
        assert table in ("violations", "audit")
        return self._ro.execute(f"SELECT * FROM {table} ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

    def top_offender(self) -> tuple[str, int] | None:
        row = self._ro.execute(
            "SELECT author, COUNT(*) c FROM violations GROUP BY author_id, author ORDER BY c DESC LIMIT 1"
        ).fetchone()
        return (row[0], row[1]) if row else None

    def prune(self) -> None:
        for table in ("violations", "audit"):
            self._w(f"DELETE FROM {table} WHERE id <= (SELECT MAX(id) FROM {table}) - ?", (LOG_RETENTION_ROWS,))
        self._w("DELETE FROM posts WHERE ts < ?", (time.time() - POST_RETENTION_DAYS * 86400,))
        self._w("DELETE FROM media_marks WHERE fuid NOT IN (SELECT fuid FROM media_marks ORDER BY ts DESC LIMIT ?)",
                (MEDIA_MARKS_MAX,))

    # ----------------------------------------------------------- edit cache
    def remember_post(self, chat_id: int, message_id: int, fp: str, media: str | None) -> None:
        """Fingerprint of a clean post, kept on disk so edit detection still
        works after a restart (no mass deletion when a buttons bot edits old posts)."""
        self.recent_posts[(chat_id, message_id)] = (fp, media)
        if len(self.recent_posts) > 20_000:
            self.recent_posts.popitem(last=False)
        self._w("INSERT INTO posts (chat_id, message_id, fp, media, ts) VALUES (?,?,?,?,?) "
                "ON CONFLICT(chat_id, message_id) DO UPDATE SET fp=excluded.fp, media=excluded.media",
                (chat_id, message_id, fp, media, time.time()))

    def post_record(self, chat_id: int, message_id: int) -> tuple[str, str | None] | None:
        rec = self.recent_posts.get((chat_id, message_id))
        if rec is not None:
            return rec
        row = self._ro.execute("SELECT fp, media FROM posts WHERE chat_id=? AND message_id=?",
                               (chat_id, message_id)).fetchone()
        return (row[0], row[1]) if row else None

    def forget_post(self, chat_id: int, message_id: int) -> None:
        self.recent_posts.pop((chat_id, message_id), None)
        self._w("DELETE FROM posts WHERE chat_id=? AND message_id=?", (chat_id, message_id))

    def set_archive_id(self, chat_id: int, message_id: int, archive_id: int) -> None:
        self._w("UPDATE posts SET archive_id=? WHERE chat_id=? AND message_id=?", (archive_id, chat_id, message_id))

    def archived(self, chat_id: int, limit: int) -> list[int]:
        """Archive message ids of the newest `limit` posts, oldest first."""
        rows = self._ro.execute("SELECT archive_id FROM posts WHERE chat_id=? AND archive_id IS NOT NULL "
                                "ORDER BY message_id DESC LIMIT ?", (chat_id, limit)).fetchall()
        return [r[0] for r in reversed(rows)]

    # ---------------------------------------------------------- raid samples
    @staticmethod
    def _keys(texts: list[str]) -> set[str]:
        """Letters-only skeletons: the same raid text re-posted with other
        spacing, punctuation, emoji or diacritics has the same skeleton."""
        from .detectors import fold_arabic

        keys = set()
        for text in texts:
            k = skeleton(fold_arabic(normalize(text)))
            if len(k) >= 6:
                keys.add(k)
        return keys

    def add_sample(self, text: str, by: int) -> bool:
        text = text.strip()[:4000]
        if not text or text in self.sample_texts:
            return False
        if by == 0 and len(self.sample_texts) >= AUTO_SAMPLES_MAX:
            return False  # automatic learning is capped; owners can always add more
        self.sample_texts.append(text)
        self.samples = SampleMatcher(self.sample_texts)
        self.sample_keys = self._keys(self.sample_texts)
        self._w("INSERT INTO samples (text, added_by, ts) VALUES (?,?,?)", (text, by, time.time()))
        return True

    def remove_sample(self, text: str) -> bool:
        text = text.strip()[:4000]
        if text not in self.sample_texts:
            return False
        self.sample_texts = [x for x in self.sample_texts if x != text]
        self.samples = SampleMatcher(self.sample_texts)
        self.sample_keys = self._keys(self.sample_texts)
        self._w("DELETE FROM samples WHERE text=?", (text,))
        return True

    def clear_samples(self) -> None:
        self.sample_texts = []
        self.samples = SampleMatcher([])
        self.sample_keys = set()
        self._w("DELETE FROM samples")

    # ---------------------------------------------------------------- seeding
    def is_empty(self) -> bool:
        return not self.admins and not self.words and "settings" not in dict(
            self._conn.execute("SELECT key, value FROM meta")
        )

    def import_seed(self, seed: dict) -> None:
        """Loads data exported from the old bot (tools/migrate_v1.py)."""
        s = seed.get("settings", {})
        flags = dict(self.settings["flags"], **s.pop("flags", {}))
        self.settings.update({k: v for k, v in s.items() if k in DEFAULT_SETTINGS})
        self.settings["flags"] = {k: v for k, v in flags.items() if k in DEFAULT_SETTINGS["flags"]}
        self.save_settings()
        for a in seed.get("admins", []):
            rights = dict(DEFAULT_RIGHTS)
            rights.update({k: v for k, v in a.get("rights", {}).items() if k in TELEGRAM_RIGHTS})
            self.save_admin(Admin(a["user_id"], a.get("name", ""), rights, bool(a.get("restricted")),
                                  a.get("added_by"), a.get("added_at", time.time())))
            if a.get("signature"):
                self.set_signature(a["signature"], a["user_id"])
        self.add_words(seed.get("words", []), by=0)
        for k, v in seed.get("stats", {}).items():
            self.bump(k, int(v))
        if seed.get("channel_id"):
            self.bind_channel(int(seed["channel_id"]))
