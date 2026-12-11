"""v5: raid fingerprints, OCR on every media type, media worker process,
single-pass word matching, priority queue, live monitor, server status."""
import asyncio
import os
import random
import time

import cv2
import numpy as np
import pytest

from bot import media_jobs, monitor, nsfw, scanner, sentinel
from bot.detectors import WordMatcher, normalize_words
from bot.engine import evaluate_ocr
from bot.handlers.panel import on_feedback
from bot.metrics import metrics
from bot.net import PriorityGate
from bot.storage import Store
from bot.workers import MediaPool, WorkerError
from tests import _jobs
from tests.test_flow import CH, OWNER, msg
from tests.test_v4 import FakeCQ, _post, jpeg, make_media_env, photo, run, video


@pytest.fixture
def env(tmp_path, monkeypatch):
    return make_media_env(tmp_path, monkeypatch)


RAID = "hacked by team hell t.me/darkhell18"


def sticker(fid="st1", fu="stu1"):
    return {"file_id": fid, "file_unique_id": fu, "type": "regular", "width": 512, "height": 512,
            "is_animated": False, "is_video": False}


# ------------------------------------------------------- raid fingerprints
def test_raid_post_is_remembered_text_and_pictures(env):
    guard, bot, risk = env
    data = jpeg(11)
    bot.files["pm"] = data
    run(_post(guard, msg(mid=1, photo=photo(), caption=RAID)))
    assert ("delete_message", (CH, 1), {}) in bot.calls
    st = guard.store
    assert "Ul" in st.media_raid and st.hash_raid and RAID in st.sample_texts
    # the same picture re-uploaded (new file id, smaller, recompressed) without any text
    guard.store.settings["emergency_mode"] = False
    small = cv2.imencode(".jpg", cv2.resize(nsfw.decode(data), (320, 240)), [cv2.IMWRITE_JPEG_QUALITY, 50])[1]
    bot.files["qm"] = small.tobytes()
    run(_post(guard, msg(mid=2, photo=photo("q", "Q"))))
    assert ("delete_message", (CH, 2), {}) in bot.calls
    assert guard.store.settings["emergency_mode"]  # a known raid picture is a raid: lockdown
    # forwarded copy (same file id): caught without downloading
    bot.downloads.clear()
    run(_post(guard, msg(mid=3, photo=photo("z"))))
    assert ("delete_message", (CH, 3), {}) in bot.calls and bot.downloads == []


def test_short_raid_text_reposted_with_decoration_is_caught(env):
    guard, bot, _ = env
    guard.store.add_sample("كسرناكم يا اغبياء ارحلوا", OWNER)  # 3 words: too short for similarity
    run(_post(guard, msg(mid=4, text="🔥 كسرناكم . يا  اغبياء!!! ارحلوا 🔥")))
    assert ("delete_message", (CH, 4), {}) in bot.calls
    run(_post(guard, msg(mid=5, text="ارحلوا يا اغبياء")))  # different words: not the same text
    assert ("delete_message", (CH, 5), {}) not in bot.calls


def test_mistake_on_raid_alert_forgets_what_was_learned(env):
    guard, bot, _ = env
    run(_post(guard, msg(mid=6, photo=photo(), caption=RAID + " extra words here")))
    ref = next(r for r, i in guard.feedback.items() if i.get("learned"))
    assert "Ul" in guard.store.media_raid
    run(on_feedback(FakeCQ(), guard, f"{ref}:0", "ar"))
    assert "Ul" not in guard.store.media_raid and not guard.store.hash_raid
    assert not any("extra words" in x for x in guard.store.sample_texts)


def test_learn_command_style_learning_of_any_media(env):
    guard, bot, _ = env
    m = msg(mid=7, sticker=sticker(), video=video())
    learned = run(scanner.learn_raid(guard, m, OWNER))
    assert {f for f, _ in learned["media"]} == {"stu1", "vu1"} and all(h is not None for _, h in learned["media"])
    bot.calls.clear()
    run(_post(guard, msg(mid=8, sticker=sticker("x", "stu1"))))
    assert ("delete_message", (CH, 8), {}) in bot.calls


def test_raid_store_persists(tmp_path):
    st = Store(tmp_path / "r.db")
    st.mark_raid("a", (1 << 64) - 3, 1)
    st.mark_raid("b", None, 1)
    st2 = Store(tmp_path / "r.db")
    assert st2.media_raid == {"a", "b"} and st2.hash_raid == [(1 << 64) - 3]
    st2.unmark_raid("a", (1 << 64) - 3)
    assert Store(tmp_path / "r.db").media_raid == {"b"}
    assert st2.clear_media_marks(2) == 1


# ------------------------------------------------------- OCR on all media
def _fake_ocr(monkeypatch, text):
    calls = []

    def ocr(img):
        calls.append(img.shape)
        return text
    monkeypatch.setattr(media_jobs, "ocr", ocr)
    monkeypatch.setattr(media_jobs, "_ocr_ready", lambda: True)
    monkeypatch.setattr(sentinel, "ocr_available", lambda: True)
    return calls


@pytest.mark.parametrize("kind", ["sticker", "video", "document", "animation"])
def test_text_inside_any_media_is_read(env, monkeypatch, kind):
    guard, bot, _ = env
    guard.store.settings["flags"]["ocr_images"] = True
    guard.store.settings["flags"]["block_gif"] = False  # GIFs are blocked by default: reach the media check
    calls = _fake_ocr(monkeypatch, "كسرة")
    media = {"sticker": sticker(), "video": video(), "animation": video("a1", "au1"),
             "document": {"file_id": "d1", "file_unique_id": "du1", "mime_type": "image/png", "file_size": 900}}[kind]
    run(_post(guard, msg(mid=10, **{kind: media})))
    assert ("delete_message", (CH, 10), {}) in bot.calls and calls
    if kind in ("video", "animation"):
        assert len(calls) >= 2  # thumbnail and frames of the video itself


def test_ocr_noise_never_deletes_as_a_link(env, monkeypatch):
    guard, bot, _ = env
    guard.store.settings["flags"]["ocr_images"] = True
    _fake_ocr(monkeypatch, "visit example.com a.bc l.co www.news.iq")
    run(_post(guard, msg(mid=11, photo=photo())))
    assert "delete_message" not in bot.names()
    assert evaluate_ocr("join t.me/darkhell18", guard.store).code == "v.link"
    assert evaluate_ocr("contact @evil_channel", guard.store).code == "v.link"
    assert evaluate_ocr("x.yz 1.5 e.g. a.bc", guard.store) is None
    assert evaluate_ocr("كــسرة", guard.store).critical


def test_real_tesseract_reads_a_sticker(env, monkeypatch):
    if not sentinel.ocr_available():
        pytest.skip("tesseract not installed")
    guard, bot, _ = env
    guard.store.settings["flags"]["ocr_images"] = True
    img = np.full((512, 512, 3), 255, np.uint8)
    cv2.putText(img, "HACKED BY TEAM", (20, 200), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (0, 0, 0), 4)
    cv2.putText(img, "t.me/darkhell18", (20, 300), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (0, 0, 0), 4)
    bot.files["st1"] = cv2.imencode(".webp", img)[1].tobytes()
    run(_post(guard, msg(mid=12, sticker=sticker())))
    assert ("delete_message", (CH, 12), {}) in bot.calls


# ------------------------------------------------------- media worker
def test_real_worker_process_crash_and_hang_recovery():
    async def go():
        pool = MediaPool()
        pool.mode = "process"
        try:
            first = await pool.run(_jobs.pid, timeout=60)
            assert first != os.getpid()  # really another process
            with pytest.raises(WorkerError):
                await pool.run(_jobs.crash, timeout=60)
            assert pool.restarts == 1 and "crash" in pool.last_error
            second = await pool.run(_jobs.pid, timeout=60)
            assert second != first  # a fresh worker
            with pytest.raises(WorkerError):
                await pool.run(_jobs.hang, timeout=1.5)
            assert pool.restarts == 2
            assert await pool.run(_jobs.pid, timeout=60) not in (first, second)
            data = jpeg(4)
            r = await pool.run(media_jobs.image_job, data, (), (), (), False, False, timeout=60)
            assert r.hash == nsfw.dhash(nsfw.decode(data))  # real work crosses the process boundary
        finally:
            pool.shutdown()
    asyncio.run(go())


def test_worker_failure_does_not_stop_protection(env, monkeypatch):
    guard, bot, risk = env

    async def broken(*a, **k):
        raise WorkerError("worker crashed")
    monkeypatch.setattr(scanner.pool, "run", broken)
    run(_post(guard, msg(mid=13, photo=photo())))
    run(_post(guard, msg(mid=14, text="k.com")))
    assert ("delete_message", (CH, 14), {}) in bot.calls and scanner._inflight == 0


# ------------------------------------------------------- word matching
def test_single_pass_matcher_equals_naive_reference():
    rng = random.Random(3)
    alphabet = ["كس", "اخت", "زق", "bad", "word", "x", "+18", "don't", "يا", "ولد"]
    for _ in range(300):
        words = {" ".join(rng.choice(alphabet) for _ in range(rng.randint(1, 3))) for _ in range(rng.randint(1, 8))}
        m = WordMatcher(sorted(words))
        for _ in range(20):
            text = normalize_words(" ".join(rng.choice(alphabet + ["مرحبا", "hello"]) for _ in range(rng.randint(0, 12))))
            toks = text.split()
            expect = False
            for w in words:
                n = normalize_words(w)
                if any(not (c.isalnum() or c.isspace()) for c in n):
                    expect |= n in text
                else:
                    k = n.split()
                    expect |= any(toks[i:i + len(k)] == k for i in range(len(toks)))
            assert (m.find(text) is not None) == expect, (words, text)
    assert len(WordMatcher(["a", "A", "b c", "+18"])) == 3


# ------------------------------------------------------- priority queue
def test_priority_gate_serves_deletions_first():
    async def go():
        gate, order = PriorityGate(limit=1), []
        await gate.acquire(0)  # busy

        async def req(name, prio):
            await gate.acquire(prio)
            order.append(name)
            gate.release()
        tasks = [asyncio.create_task(req(n, p)) for n, p in (("alert1", 3), ("download", 4), ("alert2", 3),
                                                              ("delete", 0), ("freeze", 0))]
        await asyncio.sleep(0)
        cancelled = asyncio.create_task(req("gone", 0))
        await asyncio.sleep(0)
        cancelled.cancel()
        gate.release()
        await asyncio.gather(*tasks)
        assert order == ["delete", "freeze", "alert1", "alert2", "download"]
        assert gate.active == 0 and gate.waiting == 0
    asyncio.run(go())


def test_priority_gate_is_free_without_contention():
    async def go():
        gate = PriorityGate(limit=4)
        for _ in range(3):
            await gate.acquire(3)
        assert gate.active == 3 and not gate._heap
    asyncio.run(go())


# ------------------------------------------------------- monitor & status
def test_monitor_alerts_once_and_reports_recovery(env, monkeypatch):
    guard, bot, _ = env
    metrics.reset()
    mon = monitor.Monitor(guard)
    monkeypatch.setattr(monitor, "_media_wanted", lambda g: False)
    for _ in range(5):
        metrics.add("react_ms", 4000)
    for _ in range(3):
        metrics.last_errors.append((time.time(), CH, "Bad Request: message can't be deleted"))
    monkeypatch.setattr(monitor, "memory", lambda: (95, 100))
    run(mon.check())
    texts = [c[1][1] for c in bot.calls if c[0] == "send_message"]
    assert any("بطيء" in x for x in texts) and any("رفض" in x for x in texts) and any("الذاكرة" in x for x in texts)
    n = len(texts)
    run(mon.check())  # still broken: not repeated within 30 minutes
    assert len([c for c in bot.calls if c[0] == "send_message"]) == n
    metrics.reset()
    monkeypatch.setattr(monitor, "memory", lambda: (10, 100))
    run(mon.check())
    after = [c[1][1] for c in bot.calls if c[0] == "send_message"][n:]
    assert len(after) == 3 and all("رجع طبيعي" in x for x in after)
    guard.store.settings["flags"]["live_monitor"] = False
    monkeypatch.setattr(monitor, "memory", lambda: (99, 100))
    run(mon.check())
    assert len([c for c in bot.calls if c[0] == "send_message"]) == n + 3


def test_monitor_reports_dead_worker_and_restarts(env, monkeypatch):
    guard, bot, _ = env
    mon = monitor.Monitor(guard)
    monkeypatch.setattr(monitor, "_media_wanted", lambda g: True)

    async def dead(*a, **k):
        raise WorkerError("no answer")
    monkeypatch.setattr(monitor.pool, "run", dead)
    monkeypatch.setattr(monitor.pool, "restarts", monitor.pool.restarts + 1)
    run(mon.check())
    texts = " ".join(c[1][1] for c in bot.calls if c[0] == "send_message")
    assert "ما يرد" in texts and "انعاد تشغيله" in texts


def test_server_status_reads_real_numbers(env):
    guard, bot, _ = env
    s = monitor.Monitor(guard).status()
    assert s["ram_limit"] > 0 and s["rss_bot"] > 0 and s["cpus"] >= 1 and s["disk_total"] > 0
    used, limit = monitor.memory()
    assert 0 < used <= limit
    text = monitor.Monitor(guard).render("en")
    assert "Memory" in text and "CPU" in text and "Media worker" in text
    assert monitor.human(1536) == "2KB" and monitor.human(3 * 1024 ** 3) == "3.0GB"


def test_existing_install_gets_ocr_once(tmp_path):
    st = Store(tmp_path / "o.db")
    st.settings["flags"]["ocr_images"] = False
    st.save_settings()
    st._conn.execute("DELETE FROM meta WHERE key='v5_defaults'")  # as if upgraded from v4
    assert Store(tmp_path / "o.db").settings["flags"]["ocr_images"] is True
    st2 = Store(tmp_path / "o.db")
    st2.toggle_flag("ocr_images")
    assert Store(tmp_path / "o.db").settings["flags"]["ocr_images"] is False  # the owner's choice sticks
