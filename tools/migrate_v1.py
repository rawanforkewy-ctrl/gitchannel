"""Convert the old bot's SQLite database (telegram-bot/data/bot.db) into
seed/seed.json, which the new bot imports automatically on its first start
(only when its own database is still empty).

    python tools/migrate_v1.py path/to/old/bot.db seed/seed.json
"""
import json
import sqlite3
import sys

PUNISHMENT_MAP = {"delete_only": "delete_only", "delete_restrict": "delete_restrict"}  # warn/mute/ban -> restrict


def main(src: str, dst: str) -> None:
    c = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    row = c.execute("SELECT * FROM settings LIMIT 1").fetchone()
    s = dict(row) if row else {}
    seed: dict = {"channel_id": s.get("chat_id")}
    if s:
        settings = {
            "flags": json.loads(s["flags"]),
            "image_mode": s.get("image_mode", "allow"),
            "english_mode": s.get("english_mode", "disabled"),
            "english_users": json.loads(s.get("english_selected_users") or "[]"),
            "punishment_mode": PUNISHMENT_MAP.get(s["punishment_mode"], "delete_restrict"),
            "forbidden_words_enabled": bool(s.get("forbidden_words_enabled")),
            "emergency_mode": bool(s.get("emergency_mode")),
            "emergency_trigger_count": s.get("emergency_trigger_count", 10),
            "emergency_counter": s.get("emergency_violation_counter", 0),
            "public_alerts": bool(s.get("public_alerts_enabled")),
            "alert_chat_id": s.get("alert_chat_id"),
            "flood_thresholds": json.loads(s.get("spam_thresholds") or "[[5,5],[8,10],[12,20]]"),
            "duplicate_window": s.get("duplicate_window_seconds", 60),
            "duplicate_repeat": max(2, s.get("duplicate_repeat_threshold", 3)),
        }
        if s.get("alert_template"):
            settings["alert_template"] = s["alert_template"]
        seed["settings"] = settings
    seed["admins"] = [
        {
            "user_id": a["user_id"],
            "rights": json.loads(a["telegram_rights"] or "{}"),
            "restricted": bool(a["restricted"]),
            "signature": a["signature"],
            "added_by": a["added_by"],
            "added_at": a["added_at"],
        }
        for a in c.execute("SELECT * FROM admins")
    ]
    seed["words"] = [r[0] for r in c.execute("SELECT word FROM forbidden_words ORDER BY word")]
    st = c.execute("SELECT * FROM stats LIMIT 1").fetchone()
    if st:
        seed["stats"] = {"deleted": st["deleted_messages"], "edits_blocked": st["edit_attempts"],
                         "media": st["gifs_deleted"]}
    with open(dst, "w", encoding="utf-8") as fh:
        json.dump(seed, fh, ensure_ascii=False, indent=1)
    print(f"Wrote {dst}: {len(seed['admins'])} admins, {len(seed['words'])} words")


if __name__ == "__main__":
    main(*sys.argv[1:3])
