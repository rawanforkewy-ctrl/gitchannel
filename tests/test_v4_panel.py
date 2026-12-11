"""v4 panel pages and commands through the real dispatcher (HTML validated)."""
import asyncio

import cv2
import numpy as np
import pytest

from bot import nsfw, scanner
from bot.constants import PROTECTION_FLAGS
from bot.metrics import metrics
from tests.test_panel import ADMIN, CO, OWNER, cb, feed, make_env, msg


@pytest.fixture
def env(tmp_path, monkeypatch):
    return make_env(tmp_path, monkeypatch)


def feed_drain(dp, bot, guard, *updates):
    """feed() that also waits for background tasks (owner notifications)."""
    async def go():
        for u in updates:
            await dp.feed_update(bot, u)
        await guard.drain()
    asyncio.run(go())


def _jpeg():
    img = np.full((300, 400, 3), 200, np.uint8)
    cv2.circle(img, (200, 150), 80, (30, 90, 160), -1)
    return cv2.imencode(".jpg", img)[1].tobytes()


def test_nsfw_page_levels_and_switches(env):
    dp, bot, guard, rec = env
    s = guard.store.settings
    feed(dp, bot, cb(OWNER, "p:hp"), cb(OWNER, "p:nsfw"))
    page = rec.texts()[-1]
    assert "<b>" in page and ("Porn" in page or "الإباحي" in page)
    feed_drain(dp, bot, guard, cb(OWNER, "nl:strict"), cb(OWNER, "nl:relaxed"))
    assert s["nsfw_level"] == "relaxed"
    # lowering sensitivity is reported to the other owner
    assert any(d.get("chat_id") == CO and "حساسية" in d.get("text", "") for n, d in rec.sent if n == "SendMessage")
    feed(dp, bot, cb(OWNER, "f:block_nsfw"))
    assert guard.store.rule_state("block_nsfw") == "observe"
    feed(dp, bot, cb(OWNER, "f:block_nsfw"), cb(OWNER, "f:block_nsfw"))
    assert guard.store.rule_state("block_nsfw") == "on"
    feed(dp, bot, cb(OWNER, "f:nsfw_video"), cb(OWNER, "f:nsfw_emergency"))
    assert not s["flags"]["nsfw_video"] and not s["flags"]["nsfw_emergency"]
    guard.store.mark_media("a", 1, True, OWNER)
    guard.store.mark_media("b", 2, False, OWNER)
    feed(dp, bot, cb(OWNER, "nm:bad"), cb(OWNER, "nm:ok"))
    assert not guard.store.media_bad and not guard.store.media_ok
    # admins cannot touch the filter
    feed(dp, bot, cb(ADMIN, "f:block_nsfw"), cb(ADMIN, "nl:relaxed"), cb(ADMIN, "nm:bad"))
    assert guard.store.rule_state("block_nsfw") == "on"


def test_rule_pages_show_three_states(env):
    dp, bot, guard, rec = env
    feed(dp, bot, cb(OWNER, "f:block_gif"))
    feed(dp, bot, cb(OWNER, "p:rules"))
    assert guard.store.rule_state("block_gif") == "observe"
    feed(dp, bot, cb(OWNER, "g:media"))
    kb = [d for n, d in rec.sent if n == "EditMessageText"][-1]["reply_markup"]["inline_keyboard"]
    gif = next(row[0]["text"] for row in kb if row[0]["callback_data"] == "f:block_gif")
    assert gif.startswith("◎")  # observe icon
    feed(dp, bot, cb(OWNER, "ga:media:1"))
    assert guard.store.rule_state("block_gif") == "on" and not guard.store.settings["observe"]
    # observing a sensitive rule tells the other owners
    feed_drain(dp, bot, guard, cb(OWNER, "f:block_links"))
    assert any(d.get("chat_id") == CO for n, d in rec.sent if n == "SendMessage")
    feed(dp, bot, cb(OWNER, "p:main"))
    assert "المراقبة" in rec.texts()[-1]
    assert "block_nsfw" in PROTECTION_FLAGS


def test_perf_page_and_command(env):
    dp, bot, guard, rec = env
    metrics.reset()
    feed(dp, bot, cb(OWNER, "p:hy"), cb(OWNER, "p:perf"))
    assert "لا توجد قياسات" in rec.texts()[-1]
    for v in (10.0, 20.0, 30.0):
        metrics.add("eval_us", v)
        metrics.add("delete_ms", v * 10)
        metrics.add("nsfw_ms", v)
    metrics.hits["v.nsfw"] += 2
    guard.store.add_feedback("v.nsfw", True, OWNER)
    guard.store.add_feedback("v.link", False, OWNER)
    feed(dp, bot, msg(OWNER, "/perf"), cb(OWNER, "perf:reset"))
    text = [t for t in rec.texts() if "µs" in t][-1]
    assert "20µs" in text and "200ms" in text and "1/1" in text
    assert metrics.summary("eval_us") is None
    feed(dp, bot, msg(ADMIN, "/perf"))  # admins: denied
    assert "µs" not in rec.texts()[-1]


def test_scan_command_reports_scores(env, monkeypatch):
    dp, bot, guard, rec = env
    monkeypatch.setattr(nsfw.engine, "available", lambda: True)
    monkeypatch.setattr(nsfw.engine, "score", lambda img: nsfw.Score(0.72, "FEMALE_BREAST_EXPOSED", 0.8, 0.4, 0.3, 0.8))
    rec.files["upload"] = _jpeg()
    photo = [{"file_id": "x1", "file_unique_id": "u1", "width": 800, "height": 600}]
    feed(dp, bot, msg(OWNER, caption="/scan", photo=photo,
                      caption_entities=[{"type": "bot_command", "offset": 0, "length": 5}]))
    out = rec.texts()[-1]
    assert "72%" in out and "breast" in out
    feed(dp, bot, msg(OWNER, "/scan"))
    assert "/scan" in rec.texts()[-1]  # usage
    feed(dp, bot, msg(ADMIN, caption="/scan", photo=photo,
                      caption_entities=[{"type": "bot_command", "offset": 0, "length": 5}]))
    assert "72%" not in rec.texts()[-1]


def test_feedback_buttons_owner_only(env, monkeypatch):
    dp, bot, guard, rec = env
    ref = guard.new_ref({"code": "v.nsfw", "chat": -100123, "fuid": "Z", "hash": 7, "restore": None})
    feed(dp, bot, cb(ADMIN, f"fb:{ref}:0"))
    assert "Z" not in guard.store.media_ok
    feed(dp, bot, cb(OWNER, f"fb:{ref}:0"))
    assert "Z" in guard.store.media_ok and 7 in guard.store.hash_ok
    assert len(f"fb:{ref}:r".encode()) <= 64
    scanner._cache.clear()


def test_status_page_and_command(env):
    dp, bot, guard, rec = env
    feed(dp, bot, cb(OWNER, "p:hy"), cb(OWNER, "p:status"), msg(OWNER, "/status"), cb(OWNER, "f:live_monitor"))
    page = rec.texts()[-2]
    assert "الذاكرة" in page and "المعالج" in page and "القرص" in page
    assert not guard.store.settings["flags"]["live_monitor"]
    feed(dp, bot, msg(ADMIN, "/status"))
    assert "الذاكرة" not in rec.texts()[-1]  # owners only


def test_samples_page_shows_raid_fingerprints(env):
    dp, bot, guard, rec = env
    guard.store.mark_raid("r1", 5, OWNER)
    feed(dp, bot, cb(OWNER, "p:samples"))
    assert "بصمات" in rec.texts()[-1]
    feed(dp, bot, cb(OWNER, "nm:raid"))
    assert not guard.store.media_raid
