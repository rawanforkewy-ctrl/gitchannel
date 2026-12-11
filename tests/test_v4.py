"""v4: porn/nudity filter, observe mode, feedback buttons, speed metrics."""
import asyncio
import io
import os
import time
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from aiogram.types import Message

from bot import nsfw, scanner
from bot.config import Config
from bot.engine import Actor, evaluate
from bot.guard import Guard
from bot.handlers.channel import on_edit, on_post
from bot.handlers.panel import on_feedback
from bot.metrics import Metrics, metrics
from bot.storage import Admin, Store
from tests.test_flow import CH, OWNER, FakeBot, member, msg

SKIMAGE = Path(__import__("skimage").__file__).parent / "data" if __import__("importlib").util.find_spec("skimage") \
    else None


def jpeg(seed: int = 0, size=(480, 640)) -> bytes:
    """A smooth, photo-like picture (gradients and shapes), different per seed."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size[0], 0:size[1]]
    img = np.zeros((*size, 3), np.uint8)
    for c in range(3):
        a, b = rng.uniform(-1, 1, 2)
        img[..., c] = (128 + 100 * np.sin(xx / (40 + 30 * abs(a)) + 3 * b) * np.cos(yy / (50 + 20 * c))).astype(np.uint8)
    for _ in range(4):
        x, y = int(rng.integers(0, size[1])), int(rng.integers(0, size[0]))
        cv2.circle(img, (x, y), int(rng.integers(30, 120)), tuple(int(v) for v in rng.integers(0, 255, 3)), -1)
    return cv2.imencode(".jpg", cv2.GaussianBlur(img, (9, 9), 0))[1].tobytes()


def mp4(path: str, frames: int = 60) -> None:
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 25, (320, 240))
    for i in range(frames):
        fr = np.full((240, 320, 3), (i * 3) % 255, np.uint8)
        cv2.putText(fr, str(i), (60, 130), 0, 2, (0, 0, 255), 3)
        vw.write(fr)
    vw.release()


class MediaBot(FakeBot):
    """FakeBot that can download files (bytes per file_id, or a video file)."""

    def __init__(self):
        super().__init__()
        self.files: dict[str, bytes] = {}
        self.downloads: list[str] = []

    async def download(self, file_id, destination=None, timeout=30, **_):
        self.downloads.append(file_id)
        if destination is not None:  # Telegram files keep their content whatever the local name
            tmp = str(destination) + ".mp4"
            mp4(tmp)
            os.replace(tmp, destination)
            return None
        return io.BytesIO(self.files.get(file_id) or jpeg(hash(file_id) % 7))


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    return make_media_env(tmp_path, monkeypatch)


def make_media_env(tmp_path: Path, monkeypatch):
    cfg = Config("t", frozenset({OWNER}), CH, tmp_path / "b.db", tmp_path / "none", "INFO", "", "/tg/x", "s", 0)
    store = Store(cfg.db_path)
    bot = MediaBot()
    scanner._cache.clear()
    metrics.reset()
    store.settings["flags"]["ocr_images"] = False  # these tests are about the porn filter; OCR has its own
    risk = {"value": 0.0, "frames": None}

    def fake_score_many(imgs):
        if risk["frames"] is not None and len(imgs) > 1:
            return [nsfw.Score(risk["frames"], "FEMALE_GENITALIA_EXPOSED", 0.9, 0.8) for _ in imgs]
        return [nsfw.Score(risk["value"], "FEMALE_BREAST_EXPOSED" if risk["value"] else "", 0.7, 0.5)
                for _ in imgs]

    monkeypatch.setattr(nsfw.engine, "available", lambda: True)
    monkeypatch.setattr(nsfw.engine, "score_many", fake_score_many)
    monkeypatch.setattr(nsfw.engine, "score", lambda img: fake_score_many([img])[0])
    return Guard(bot, store, cfg), bot, risk


def run(coro):
    return asyncio.run(coro)


async def _post(guard, m, edit=False):
    await (on_edit if edit else on_post)(m, guard)
    await guard.drain()
    await guard.drain()  # the media scan spawns enforcement, which spawns alerts


def photo(prefix="p", fu="U"):
    return [{"file_id": f"{prefix}s", "file_unique_id": f"{fu}s", "width": 90, "height": 68},
            {"file_id": f"{prefix}m", "file_unique_id": f"{fu}m", "width": 800, "height": 600, "file_size": 50_000},
            {"file_id": f"{prefix}l", "file_unique_id": f"{fu}l", "width": 1280, "height": 960}]


def video(fid="v1", fu="vu1", size=50_000, thumb=True):
    v = {"file_id": fid, "file_unique_id": fu, "width": 320, "height": 240, "duration": 3, "file_size": size}
    if thumb:
        v["thumbnail"] = {"file_id": f"{fid}t", "file_unique_id": f"{fu}t", "width": 320, "height": 240}
    return v


def alerts(bot):
    return [c for c in bot.calls if c[0] == "send_message"]


# ------------------------------------------------------------- fusion maths
def test_fusion_needs_both_models_to_agree():
    # detector alone on a skin-coloured texture (colour chart: "buttocks 83%")
    tex = nsfw.fuse({"BUTTOCKS_EXPOSED": 0.83}, {"neutral": 0.99, "porn": 0.0, "hentai": 0.0, "sexy": 0.0})
    assert tex.risk < nsfw.LEVELS["strict"]
    # classifier alone on a sports photo ("porn 49%")
    sport = nsfw.fuse({}, {"neutral": 0.5, "porn": 0.49, "hentai": 0.0, "sexy": 0.01})
    assert sport.risk < nsfw.LEVELS["strict"]
    # both agree -> very high
    porn = nsfw.fuse({"FEMALE_GENITALIA_EXPOSED": 0.8}, {"porn": 0.7, "hentai": 0.0, "sexy": 0.2, "neutral": 0.1})
    assert porn.risk >= nsfw.CRITICAL and porn.part == "FEMALE_GENITALIA_EXPOSED"
    # drawn porn has no real body parts: hentai counts on its own
    assert nsfw.fuse({}, {"hentai": 0.85, "porn": 0.0, "sexy": 0.0, "drawings": 0.15}).risk >= 0.8
    # classifier very sure, detector blind -> still caught
    assert nsfw.fuse({}, {"porn": 0.97, "hentai": 0.0, "sexy": 0.0}).risk >= nsfw.LEVELS["balanced"]
    # detector alone (classifier not installed): more careful, still catches the obvious
    assert nsfw.fuse({"MALE_GENITALIA_EXPOSED": 0.8}, None).risk == pytest.approx(0.68)
    assert nsfw.fuse({"BUTTOCKS_EXPOSED": 0.83}, None).risk < nsfw.LEVELS["balanced"]


def test_strict_counts_suggestive_only_when_a_body_is_shown():
    football = nsfw.fuse({"FACE_MALE": 0.8}, {"sexy": 0.93, "porn": 0.0, "hentai": 0.0, "neutral": 0.07})
    assert football.at("strict") < nsfw.LEVELS["strict"]
    bikini = nsfw.fuse({"FEMALE_BREAST_COVERED": 0.7}, {"sexy": 0.85, "porn": 0.05, "hentai": 0.0})
    assert bikini.at("strict") >= nsfw.LEVELS["strict"] and bikini.at("balanced") < nsfw.LEVELS["balanced"]


def test_video_frames_combine_needs_two_borderline_frames():
    one = nsfw.combine([nsfw.Score(0.65), nsfw.Score(0.1), nsfw.Score(0.05)])
    assert one.risk < 0.6  # a single odd borderline frame does not delete a video
    two = nsfw.combine([nsfw.Score(0.65), nsfw.Score(0.62), nsfw.Score(0.05)])
    assert two.risk >= 0.6 and two.frames == 3
    sure = nsfw.combine([nsfw.Score(0.98), nsfw.Score(0.0)])
    assert sure.risk >= nsfw.CRITICAL - 0.1


def test_decode_dhash_and_near():
    data = jpeg(3)
    img = nsfw.decode(data)
    assert img is not None and img.shape[2] == 3
    small = cv2.imencode(".jpg", cv2.resize(img, None, fx=0.5, fy=0.5), [cv2.IMWRITE_JPEG_QUALITY, 60])[1].tobytes()
    h1, h2 = nsfw.dhash(img), nsfw.dhash(nsfw.decode(small))
    assert nsfw.near(h1, [h2])  # re-encoded, resized copy is recognised
    assert not nsfw.near(h1, [nsfw.dhash(nsfw.decode(jpeg(99)))])
    # transparent sticker -> composited on white, grayscale -> 3 channels
    rgba = np.zeros((64, 64, 4), np.uint8)
    assert nsfw.decode(cv2.imencode(".png", rgba)[1].tobytes()).mean() == 255
    assert nsfw.decode(cv2.imencode(".png", np.zeros((40, 40), np.uint8))[1].tobytes()).shape == (40, 40, 3)
    assert nsfw.decode(b"not an image") is None
    big = nsfw.decode(cv2.imencode(".png", np.zeros((3000, 1500, 3), np.uint8))[1].tobytes())
    assert max(big.shape[:2]) == nsfw.MAX_SIDE


def test_video_frames_sampling(tmp_path):
    p = str(tmp_path / "v.mp4")
    mp4(p, 90)
    frames = nsfw.video_frames(p, 6)
    assert len(frames) == 6 and len({int(f.mean()) for f in frames}) > 3  # spread over the clip
    assert nsfw.video_frames(str(tmp_path / "missing.mp4")) == []


# ------------------------------------------------------- real models (if present)
real = pytest.mark.skipif(not nsfw.Engine().available() or SKIMAGE is None, reason="models not installed")


@real
def test_real_models_do_not_flag_safe_pictures(monkeypatch):
    eng = nsfw.Engine()
    assert eng.load()
    risks = []
    for f in sorted(os.listdir(SKIMAGE)):
        if f.endswith((".png", ".jpg")):
            img = nsfw.decode((SKIMAGE / f).read_bytes())
            if img is not None:
                risks.append((eng.score(img).at("balanced"), f))
    assert len(risks) > 15
    assert max(risks)[0] < nsfw.LEVELS["balanced"], max(risks)
    # batch == single
    imgs = [nsfw.decode((SKIMAGE / "astronaut.png").read_bytes()), nsfw.decode((SKIMAGE / "coffee.png").read_bytes())]
    batch = eng.score_many(imgs)
    assert [round(s.risk, 3) for s in batch] == [round(eng.score(i).risk, 3) for i in imgs]


# ---------------------------------------------------------------- targets
def test_targets_cover_every_visual_kind():
    now = int(time.time())
    m = Message.model_validate({
        "message_id": 1, "date": now, "chat": {"id": CH, "type": "channel"},
        "photo": photo(),
        "external_reply": {"origin": {"type": "hidden_user", "date": now, "sender_user_name": "x"},
                           "photo": photo("q", "Q")},
    })
    ts = scanner.targets(m)
    assert [(t.kind, t.file_id, t.fuid) for t in ts] == [("image", "pm", "Ul"), ("image", "qm", "Ql")]
    assert scanner.targets(m, big_photo=True)[0].file_id == "pl"

    anim = Message.model_validate({"message_id": 2, "date": now, "chat": {"id": CH, "type": "channel"},
                                   "animation": video("a1", "au1"),
                                   "document": dict(video("a1", "au1"), mime_type="video/mp4")})
    ts = scanner.targets(anim)
    assert len(ts) == 1 and ts[0].kind == "video" and ts[0].thumb == "a1t"  # GIF = animation + document, once

    tgs = {"file_id": "s1", "file_unique_id": "su1", "type": "regular", "width": 512, "height": 512,
           "is_animated": True, "is_video": False,
           "thumbnail": {"file_id": "s1t", "file_unique_id": "s1tu", "width": 128, "height": 128}}
    webp = dict(tgs, file_id="s2", file_unique_id="su2", is_animated=False)
    webm = dict(tgs, file_id="s3", file_unique_id="su3", is_animated=False, is_video=True)
    kinds = []
    for st in (tgs, webp, webm):
        mm = Message.model_validate({"message_id": 3, "date": now, "chat": {"id": CH, "type": "channel"}, "sticker": st})
        kinds.append((scanner.targets(mm)[0].kind, scanner.targets(mm)[0].file_id))
    assert kinds == [("thumb", "s1t"), ("image", "s2"), ("video", "s3")]

    pdf = {"file_id": "d1", "file_unique_id": "du1", "mime_type": "application/pdf",
           "thumbnail": {"file_id": "d1t", "file_unique_id": "d1tu", "width": 90, "height": 90}}
    png = {"file_id": "d2", "file_unique_id": "du2", "mime_type": "image/png", "file_size": 1000}
    for doc, want in ((pdf, ("thumb", "d1t")), (png, ("image", "d2"))):
        mm = Message.model_validate({"message_id": 4, "date": now, "chat": {"id": CH, "type": "channel"},
                                     "document": doc})
        t = scanner.targets(mm)[0]
        assert (t.kind, t.file_id) == want

    paid = Message.model_validate({"message_id": 5, "date": now, "chat": {"id": CH, "type": "channel"},
                                   "paid_media": {"star_count": 5, "paid_media": [{"type": "photo", "photo": photo()}]}})
    assert scanner.targets(paid)[0].file_id == "pm"

    rich = Message.model_validate({"message_id": 6, "date": now, "chat": {"id": CH, "type": "channel"},
                                   "rich_message": {"blocks": [{"type": "collage", "blocks": [
                                       {"type": "photo", "photo": photo("r", "R")},
                                       {"type": "video", "video": video("rv", "rvu")}]}]}})
    assert [t.file_id for t in scanner.targets(rich)] == ["rm", "rv"]
    assert scanner.has_visual(rich) and not scanner.has_visual(msg(text="hi"))

    # replies to an earlier post are not re-checked (that post was checked when published)
    reply = Message.model_validate({"message_id": 7, "date": now, "chat": {"id": CH, "type": "channel"}, "text": "x",
                                    "reply_to_message": {"message_id": 1, "date": now,
                                                         "chat": {"id": CH, "type": "channel"}, "photo": photo()}})
    assert scanner.targets(reply) == []


# -------------------------------------------------------------- live flow
def test_porn_photo_deleted_with_feedback_buttons_but_admin_not_punished(env):
    guard, bot, risk = env
    risk["value"] = 0.75  # deleted, but below "certain": no punishment, no emergency
    guard.store.save_admin(Admin(55, "Ali"))
    guard.store.set_signature("Ali", 55)
    bot.live_admins = [member(55, "Ali")]
    run(_post(guard, msg(mid=5, sig="Ali", photo=photo())))
    assert ("delete_message", (CH, 5), {}) in bot.calls
    assert "promote_chat_member" not in bot.names() and not guard.store.settings["emergency_mode"]
    assert guard.store.stats["nsfw"] == 1 and guard.store.stats["nsfw_scanned"] == 1
    owner_alert = next(c for c in alerts(bot) if c[1][0] == OWNER)
    kb = owner_alert[2]["reply_markup"].inline_keyboard[0]
    assert [b.callback_data.split(":")[-1] for b in kb] == ["1", "0"]
    admin_alert = next(c for c in alerts(bot) if c[1][0] == 55)
    assert admin_alert[2]["reply_markup"] is None  # only owners rate
    assert guard.store.post_record(CH, 5) is None


def test_certain_porn_triggers_emergency_and_is_learned(env):
    guard, bot, risk = env
    risk["value"] = 0.97
    run(_post(guard, msg(mid=6, photo=photo())))
    assert ("delete_message", (CH, 6), {}) in bot.calls
    assert guard.store.settings["emergency_mode"]
    assert "Ul" in guard.store.media_bad and guard.store.hash_bad
    texts = " ".join(c[1][1] for c in alerts(bot))
    assert "إباحي" in texts
    # the same picture forwarded again: no download, no model
    bot.downloads.clear()
    risk["value"] = 0.0
    run(_post(guard, msg(mid=7, photo=photo("x"))))  # same file_unique_id "Ul"
    assert ("delete_message", (CH, 7), {}) in bot.calls and bot.downloads == []


def test_reupload_recognised_by_picture_fingerprint(env):
    guard, bot, risk = env
    data = jpeg(5)
    guard.store.mark_media("old", nsfw.dhash(nsfw.decode(data)), True, OWNER)
    bot.files["pm"] = cv2.imencode(".jpg", cv2.resize(nsfw.decode(data), (400, 300)))[1].tobytes()
    run(_post(guard, msg(mid=8, photo=photo())))  # new file id, model says clean
    assert ("delete_message", (CH, 8), {}) in bot.calls
    assert guard.store.stats["nsfw"] == 1


def test_allowed_picture_and_disabled_filter_and_exempt_admin(env):
    guard, bot, risk = env
    risk["value"] = 0.99
    guard.store.mark_media("Ul", None, False, OWNER)
    run(_post(guard, msg(mid=9, photo=photo())))
    assert "delete_message" not in bot.names() and bot.downloads == []

    guard.store.settings["flags"]["block_nsfw"] = False
    run(_post(guard, msg(mid=10, photo=photo("z", "Z"))))
    assert "delete_message" not in bot.names()

    guard.store.settings["flags"]["block_nsfw"] = True
    guard.store.save_admin(Admin(55, "Ali", protection_exempt=True))
    guard.store.set_signature("Ali", 55)
    bot.live_admins = [member(55, "Ali")]
    run(_post(guard, msg(mid=11, sig="Ali", photo=photo("y", "Y"))))
    assert "delete_message" not in bot.names()


def test_video_thumbnail_then_full_frames(env):
    guard, bot, risk = env
    risk["value"], risk["frames"] = 0.05, 0.95  # thumbnail looks clean, the video itself is not
    run(_post(guard, msg(mid=12, video=video())))
    assert bot.downloads == ["v1t", "v1"]
    assert ("delete_message", (CH, 12), {}) in bot.calls
    # deep video scan off -> thumbnail only
    guard.store.settings["flags"]["nsfw_video"] = False
    bot.calls.clear()
    bot.downloads.clear()
    run(_post(guard, msg(mid=13, video=video("v2", "vu2"))))
    assert bot.downloads == ["v2t"] and "delete_message" not in bot.names()
    # too big for the Bot API -> thumbnail only
    guard.store.settings["flags"]["nsfw_video"] = True
    bot.downloads.clear()
    run(_post(guard, msg(mid=14, video=video("v3", "vu3", size=50 * 1024 * 1024))))
    assert bot.downloads == ["v3t"]


def test_bad_item_condemns_the_whole_album(env):
    guard, bot, risk = env
    run(_post(guard, msg(mid=20, media_group_id="g1", photo=photo("a", "A"))))
    risk["value"] = 0.8
    run(_post(guard, msg(mid=21, media_group_id="g1", photo=photo("b", "B"))))
    deleted = [c for c in bot.calls if c[0] in ("delete_message", "delete_messages")]
    assert deleted and set(deleted[-1][1][1]) == {20, 21}
    run(_post(guard, msg(mid=22, media_group_id="g1", photo=photo("c", "C"))))  # late arrival
    assert ("delete_message", (CH, 22), {}) in bot.calls


def test_swapped_picture_in_an_edit_is_checked(env):
    guard, bot, risk = env
    run(_post(guard, msg(mid=30, photo=photo())))
    guard.store.settings["flags"]["block_edited_media"] = False
    risk["value"] = 0.8
    run(_post(guard, msg(mid=30, photo=photo("n", "N"), edit_date=int(time.time())), edit=True))
    assert ("delete_message", (CH, 30), {}) in bot.calls


def test_observe_mode_reports_porn_without_deleting(env):
    guard, bot, risk = env
    risk["value"] = 0.97
    guard.store.settings["observe"] = ["block_nsfw"]
    run(_post(guard, msg(mid=31, photo=photo())))
    assert "delete_message" not in bot.names() and not guard.store.settings["emergency_mode"]
    assert guard.store.stats["observed"] == 1
    assert any("المراقبة" in c[1][1] for c in alerts(bot))


class FakeCQ:
    def __init__(self, uid=OWNER):
        self.from_user = SimpleNamespace(id=uid)
        self.answers, self.markups = [], []
        self.message = SimpleNamespace(edit_reply_markup=self._markup)

    async def _markup(self, reply_markup=None):
        self.markups.append(reply_markup)

    async def answer(self, text=None, show_alert=False):
        self.answers.append(text)


def test_mistake_allows_the_picture_and_reposts_it(env):
    guard, bot, risk = env
    risk["value"] = 0.8
    run(_post(guard, msg(mid=40, photo=photo(), caption="<b>hi</b>",
                         caption_entities=[{"type": "bold", "offset": 0, "length": 2}])))
    ref = next(r for r, i in guard.feedback.items() if i["code"] == "v.nsfw")
    cq = FakeCQ()
    run(on_feedback(cq, guard, f"{ref}:0", "ar"))
    assert "Ul" in guard.store.media_ok and "Ul" not in guard.store.media_bad
    assert cq.markups[-1].inline_keyboard[0][0].callback_data == f"fb:{ref}:r"
    run(on_feedback(cq, guard, f"{ref}:0", "ar"))
    assert cq.answers[-1] == "تم تقييمه من قبل"
    run(on_feedback(cq, guard, f"{ref}:r", "ar"))
    sent = [c for c in bot.calls if c[0] == "send_photo"]
    assert sent and sent[0][1] == (CH, "pl") and sent[0][2]["caption"] == "<b>hi</b>"
    assert sent[0][2]["parse_mode"] is None and sent[0][2]["caption_entities"][0].type == "bold"
    run(on_feedback(cq, guard, f"{ref}:r", "ar"))
    assert len([c for c in bot.calls if c[0] == "send_photo"]) == 1  # never twice
    assert guard.store.feedback_stats() == [("v.nsfw", 0, 1)]
    # next time: allowed instantly
    bot.calls.clear()
    risk["value"] = 0.99
    run(_post(guard, msg(mid=41, photo=photo())))
    assert "delete_message" not in bot.names()
    run(on_feedback(FakeCQ(), guard, "deadbeef:1", "en"))  # expired ref: no crash


def test_correct_rating_remembers_porn(env):
    guard, bot, risk = env
    risk["value"] = 0.7
    run(_post(guard, msg(mid=42, photo=photo())))
    ref = next(r for r, i in guard.feedback.items() if i["code"] == "v.nsfw")
    run(on_feedback(FakeCQ(), guard, f"{ref}:1", "ar"))
    assert "Ul" in guard.store.media_bad and guard.store.feedback_stats() == [("v.nsfw", 1, 0)]
    assert "Ul" in Store(guard.cfg.db_path).media_bad  # persisted


def test_media_marks_persist_with_64bit_hashes(tmp_path):
    st = Store(tmp_path / "m.db")
    big = (1 << 64) - 5
    st.mark_media("f1", big, True, 1)
    st.mark_media("f2", 12345, False, 1)
    st.mark_media("f2", 12345, True, 1)  # changed its mind: allowed -> porn
    st2 = Store(tmp_path / "m.db")
    assert st2.media_bad == {"f1", "f2"} and big in st2.hash_bad and 12345 in st2.hash_bad and not st2.hash_ok
    assert st2.clear_media_marks(True) == 2 and not Store(tmp_path / "m.db").media_bad


def test_raid_skips_media_checks_beyond_capacity(env, monkeypatch):
    guard, bot, risk = env
    monkeypatch.setattr(scanner, "_inflight", scanner.MAX_INFLIGHT)
    run(_post(guard, msg(mid=50, photo=photo())))
    assert bot.downloads == [] and metrics.counts["scan_skipped"] == 1


def test_scan_failure_never_breaks_the_bot(env, monkeypatch):
    guard, bot, risk = env

    async def boom(*a, **k):
        raise RuntimeError("network down")
    monkeypatch.setattr(bot, "download", boom)
    run(_post(guard, msg(mid=51, photo=photo())))
    assert "delete_message" not in bot.names() and scanner._inflight == 0


# ------------------------------------------------------------ observe mode
def test_observed_rule_reports_and_never_hides_a_real_violation(env):
    guard, bot, _ = env
    st = guard.store
    assert st.cycle_rule("block_links") == "observe"
    run(_post(guard, msg(mid=60, text="visit k.com")))
    assert "delete_message" not in bot.names() and st.stats["observed"] == 1
    # an observed rule that matches first must not shield a rule that deletes
    st.settings["flags"]["block_forwards"] = True
    st.settings["observe"] = ["block_forwards"]
    fwd = msg(mid=61, text="visit k.com",
              forward_origin={"type": "hidden_user", "date": int(time.time()), "sender_user_name": "x"})
    v = evaluate(fwd, Actor("anonymous"), st, None)
    assert v.code == "v.link" and not v.observe
    st.settings["observe"] = ["block_forwards", "block_links"]
    v = evaluate(fwd, Actor("anonymous"), st, None)
    assert v.observe and v.code == "f.block_forwards" and not v.critical
    # settings-based rules stay off in the observe pass
    st.settings["observe"] = ["block_links"]
    st.settings["image_mode"] = "block_all"
    assert evaluate(msg(mid=62, photo=photo()), Actor("anonymous"), st, None).observe is False


def test_observed_raid_rule_does_not_trigger_emergency(env):
    guard, bot, _ = env
    guard.store.settings["observe"] = ["anti_kasra"]
    run(_post(guard, msg(mid=63, text="كسرة")))
    assert "delete_message" not in bot.names() and not guard.store.settings["emergency_mode"]


def test_observe_mode_for_edits(env):
    guard, bot, _ = env
    run(_post(guard, msg(mid=64, text="original")))
    guard.store.settings["observe"] = ["block_edited_text"]
    run(_post(guard, msg(mid=64, text="changed", edit_date=int(time.time())), edit=True))
    assert "delete_message" not in bot.names() and guard.store.stats["observed"] == 1


def test_rule_cycle_persists_and_group_switch_clears(tmp_path):
    st = Store(tmp_path / "c.db")
    assert [st.cycle_rule("block_gif") for _ in range(3)] == ["observe", "off", "on"]
    st.cycle_rule("block_gif")
    st2 = Store(tmp_path / "c.db")
    assert st2.rule_state("block_gif") == "observe"
    st2.toggle_flag("block_gif")  # a plain toggle always leaves observe mode
    assert st2.rule_state("block_gif") == "off" and "block_gif" not in st2.settings["observe"]
    st2.settings["observe"] = ["block_gif", "not_a_rule"]
    st2.save_settings()
    assert Store(tmp_path / "c.db").settings["observe"] == ["block_gif"]


# ------------------------------------------------------------------ metrics
def test_metrics_summary():
    m = Metrics(size=100)
    assert m.summary("x") is None
    for i in range(1, 101):
        m.add("x", i)
    n, med, p95, mx = m.summary("x")
    assert (n, med, p95, mx) == (100, 51, 96, 100)


def test_reaction_metrics_are_recorded(env):
    guard, bot, _ = env
    run(_post(guard, msg(mid=70, text="k.com")))
    run(_post(guard, msg(mid=71, text="hello")))
    assert metrics.summary("eval_us")[0] == 2 and metrics.summary("react_ms")[0] == 1
    assert metrics.summary("delete_ms")[0] == 1 and metrics.hits["v.link"] == 1


def test_single_digest_alert_keeps_buttons(env):
    guard, bot, _ = env
    guard.store.settings["alert_digest_seconds"] = 0

    async def go(n):
        for i in range(n):
            await on_post(msg(mid=72 + i, text="k.com"), guard)
        await guard.drain()
        await asyncio.sleep(0.05)  # let the digest flush
    run(go(1))
    a = next(c for c in alerts(bot) if c[1][0] == OWNER)
    assert a[2]["reply_markup"] is not None  # alone: keeps its buttons
    bot.calls.clear()
    run(go(3))
    merged = [c for c in alerts(bot) if c[1][0] == OWNER]
    assert len(merged) == 1 and merged[0][2]["reply_markup"] is None  # merged digest: no per-item buttons


# ---------------------------------------------------------------- security
def _png_header_only(w: int, h: int) -> bytes:
    """A tiny PNG whose header claims w x h pixels (a decompression bomb)."""
    import struct
    import zlib

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"\x00" * 64)) + chunk(b"IEND", b"")


def test_decompression_bomb_is_never_decoded():
    import resource

    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    for w, h in ((30000, 30000), (100_000, 100_000), (9000, 9000)):
        assert nsfw._too_big(_png_header_only(w, h))  # refused from the header alone
        assert nsfw.decode(_png_header_only(w, h)) is None
    assert not nsfw._too_big(_png_header_only(1000, 1000))
    grown_mb = (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before) / 1024
    assert grown_mb < 100, f"decoder allocated {grown_mb:.0f} MB"
    assert nsfw.decode(b"\x89PNG\r\n\x1a\n garbage") is None


def test_sixteen_bit_and_oversized_pictures_are_normalised():
    img16 = (np.random.default_rng(0).integers(0, 65535, (100, 120, 3))).astype(np.uint16)
    out = nsfw.decode(cv2.imencode(".png", img16)[1].tobytes())
    assert out.dtype == np.uint8 and out.shape == (100, 120, 3)


def test_bomb_posted_as_a_file_does_not_crash_the_bot(env):
    guard, bot, risk = env
    bot.files["bomb"] = _png_header_only(60000, 60000)
    doc = {"file_id": "bomb", "file_unique_id": "bombu", "mime_type": "image/png", "file_size": 200}
    run(_post(guard, msg(mid=90, document=doc)))
    run(_post(guard, msg(mid=91, text="k.com")))  # still protecting
    assert ("delete_message", (CH, 91), {}) in bot.calls and scanner._inflight == 0
