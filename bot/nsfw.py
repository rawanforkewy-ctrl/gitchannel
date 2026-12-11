"""Nudity / pornography detection, offline on the CPU (~30 ms a picture).

Two small ONNX models look at every picture:

* NudeNet 320n: a YOLOv8n detector shipped inside the ``nudenet`` package.
  It finds exposed body parts. Strong on real photos.
* A 5-class MobileNetV2 classifier (GantMan's nsfw_model, ONNX build from
  github.com/Fyko/nsfw): drawings / hentai / neutral / porn / sexy. It judges
  the whole picture and catches drawn porn that a body-part detector misses.

The two are fused with a noisy-OR: a picture both find suspicious scores
higher than either alone, and one model's blind spot is covered by the
other. Pictures never leave the server.

This module knows nothing about Telegram: bytes / frames in, a Score out.
"""
from __future__ import annotations

import importlib.util
import logging
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

# Sensitivity -> minimum fused risk to delete.
LEVELS: dict[str, float] = {"strict": 0.45, "balanced": 0.6, "relaxed": 0.8}
CRITICAL = 0.9  # near-certain porn: may trigger emergency mode
LEARN = 0.9  # auto-remember pictures this sure, so re-posts are blocked instantly

# NudeNet labels, in model output order.
PARTS = (
    "FEMALE_GENITALIA_COVERED", "FACE_FEMALE", "BUTTOCKS_EXPOSED", "FEMALE_BREAST_EXPOSED",
    "FEMALE_GENITALIA_EXPOSED", "MALE_BREAST_EXPOSED", "ANUS_EXPOSED", "FEET_EXPOSED", "BELLY_COVERED",
    "FEET_COVERED", "ARMPITS_COVERED", "ARMPITS_EXPOSED", "FACE_MALE", "BELLY_EXPOSED",
    "MALE_GENITALIA_EXPOSED", "ANUS_COVERED", "FEMALE_BREAST_COVERED", "BUTTOCKS_COVERED",
)
# Exposed parts that make a picture pornographic, and how much each counts.
EXPLICIT: dict[str, float] = {
    "FEMALE_GENITALIA_EXPOSED": 1.0, "MALE_GENITALIA_EXPOSED": 1.0, "ANUS_EXPOSED": 1.0,
    "FEMALE_BREAST_EXPOSED": 0.9, "BUTTOCKS_EXPOSED": 0.75,
}
CLASSES = ("drawings", "hentai", "neutral", "porn", "sexy")
CLASSIFIER_FILE = "nsfw_mobilenet.onnx"
MAX_SIDE = 1024  # bigger pictures are shrunk first: the models look at 320/224 px anyway
# Decompression bombs: a 1 MB file can claim 30000x30000 pixels (GBs once
# decoded) and kill the bot, leaving the channel unprotected for a raid. The
# size is read from the header first; anything bigger is never decoded.
MAX_PIXELS = 40_000_000
os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", str(MAX_PIXELS))


# Covered or exposed intimate areas: "a body is shown", which is what makes
# the classifier's "sexy" verdict believable (alone it calls football photos sexy).
SENSITIVE = frozenset(EXPLICIT) | {"FEMALE_BREAST_COVERED", "BUTTOCKS_COVERED", "FEMALE_GENITALIA_COVERED"}


@dataclass(slots=True)
class Score:
    risk: float = 0.0  # fused 0..1
    part: str = ""  # strongest explicit body part found
    part_score: float = 0.0
    porn: float = 0.0  # classifier: porn + hentai
    sexy: float = 0.0  # classifier: suggestive (only counts in strict mode)
    body: float = 0.0  # strongest intimate area (covered or not) the detector saw
    frames: int = 1

    def at(self, level: str) -> float:
        """Risk as seen by a sensitivity level: strict also counts suggestive
        pictures (lingerie, swimwear), but only when a body is actually shown."""
        if level == "strict" and self.body >= 0.4:
            return max(self.risk, self.sexy * 0.8)
        return self.risk

    def short(self) -> str:
        bits = [f"{round(self.risk * 100)}%"]
        if self.part:
            bits.append(self.part.split("_EXPOSED")[0].lower().replace("_", " "))
        if self.frames > 1:
            bits.append(f"{self.frames}f")
        return " · ".join(bits)


def fuse(parts: dict[str, float], probs: dict[str, float] | None) -> Score:
    part, part_score, det = "", 0.0, 0.0
    for name, weight in EXPLICIT.items():
        sc = parts.get(name, 0.0)
        if sc * weight > det:
            det, part, part_score = sc * weight, name, sc
    body = max((parts.get(k, 0.0) for k in SENSITIVE), default=0.0)
    porn = hentai = sexy = 0.0
    cls = 0.0
    if probs:
        porn, hentai, sexy = probs.get("porn", 0.0), probs.get("hentai", 0.0), probs.get("sexy", 0.0)
        # Each model must be backed by the other (checked on real photos):
        # * the detector alone fires on skin-coloured textures (a colour chart
        #   scored "buttocks 83%"): with nothing suggestive in the classifier
        #   it counts 60%, from 20% suggestive upward fully;
        # * the classifier alone calls sports photos porn (basketball: 49%):
        #   without an exposed part its photo-porn score only counts above 30%,
        #   rescaled. Drawn porn (hentai) has no real body parts to find, so it
        #   counts as is.
        det *= min(1.0, 0.6 + 2.0 * (porn + hentai + sexy))
        photo = porn if det >= 0.3 else max(0.0, (porn - 0.3) / 0.7)
        cls = min(1.0, photo + hentai)
    else:
        # Detector alone (classifier not installed): nothing can confirm it, and
        # it does fire on skin-coloured textures, so it counts for 85%.
        det *= 0.85
    risk = 1.0 - (1.0 - det) * (1.0 - cls)
    return Score(round(risk, 4), part, round(part_score, 4), round(porn + hentai, 4), round(sexy, 4), round(body, 4))


def combine(scores: list[Score]) -> Score:
    """Several frames of one video: a single very sure frame is enough, a
    single borderline one is not (one odd frame should not delete a video)."""
    if not scores:
        return Score()
    ranked = sorted(scores, key=lambda s: s.risk, reverse=True)
    best = ranked[0]
    risk = best.risk if len(ranked) == 1 else max(best.risk * 0.9, ranked[1].risk)
    sexy = sorted((s.sexy for s in scores), reverse=True)
    sexy_v = sexy[0] if len(sexy) == 1 else max(sexy[0] * 0.9, sexy[1])
    return Score(round(risk, 4), best.part, best.part_score, best.porn, round(sexy_v, 4),
                 max(s.body for s in scores), len(scores))


# ----------------------------------------------------------------- images
def _too_big(data: bytes) -> bool:
    """Read only the header. True when the picture is too large to decode
    safely, or so broken that even its header cannot be read."""
    import io

    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(data)) as im:
            w, h = im.size
    except Image.DecompressionBombError:
        return True
    except (UnidentifiedImageError, OSError, ValueError):
        return False  # unknown to Pillow: OpenCV's own pixel limit still applies
    return w * h > MAX_PIXELS


def decode(data: bytes):
    """Picture bytes (jpeg/png/webp/gif first frame) -> BGR uint8, or None.
    Transparent stickers are put on white, not black."""
    import cv2
    import numpy as np

    if _too_big(data):
        log.warning("Refused to decode an oversized picture (%d bytes)", len(data))
        return None
    try:
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
    except cv2.error:
        return None
    if img is None or img.size == 0:
        return None
    if img.dtype != np.uint8:  # 16-bit / float pictures
        img = (img >> 8).astype(np.uint8) if img.dtype == np.uint16 else \
            np.clip(img.astype(np.float32) * (255.0 if img.max() <= 1.0 else 1.0), 0, 255).astype(np.uint8)
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    elif img.shape[2] == 4:
        alpha = img[:, :, 3:4].astype(np.float32) / 255.0
        img = (img[:, :, :3].astype(np.float32) * alpha + 255.0 * (1.0 - alpha)).astype(np.uint8)
    return shrink(img)


def shrink(img):
    import cv2

    h, w = img.shape[:2]
    if max(h, w) <= MAX_SIDE:
        return img
    k = MAX_SIDE / max(h, w)
    return cv2.resize(img, (max(1, int(w * k)), max(1, int(h * k))), interpolation=cv2.INTER_AREA)


def dhash(img) -> int:
    """64-bit difference hash: survives re-encoding, resizing and small edits,
    so a re-upload of a known picture is recognised without the models."""
    import cv2

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    out = 0
    for b in bits:
        out = (out << 1) | int(b)
    return out


def near(h: int, hashes, limit: int = 6) -> bool:
    return any((h ^ x).bit_count() <= limit for x in hashes)


def video_frames(path: str, n: int = 6, budget: float = 4.0) -> list:
    """`n` frames spread over the clip (skipping the very first, which is
    often a black or title frame). Stops early when the time budget runs out."""
    import cv2

    cap = cv2.VideoCapture(path)
    frames: list = []
    try:
        if not cap.isOpened():
            return frames
        w, h = cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0, cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0
        if w * h > MAX_PIXELS:  # a crafted huge-resolution video: never decode it
            log.warning("Refused to decode an oversized video (%dx%d)", w, h)
            return frames
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        start = time.monotonic()
        if total > n:
            for i in range(n):
                idx = int(total * (i + 0.5) / n)
                cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                ok, frame = cap.read()
                if ok and frame is not None:
                    frames.append(shrink(frame))
                if time.monotonic() - start > budget:
                    break
        else:  # unknown length or very short: read through, keep up to n
            while len(frames) < n and time.monotonic() - start < budget:
                ok, frame = cap.read()
                if not ok:
                    break
                frames.append(shrink(frame))
    finally:
        cap.release()
    return frames


# ----------------------------------------------------------------- models
def _detector_path() -> Path | None:
    custom = os.environ.get("NUDENET_MODEL")
    if custom:
        return Path(custom) if Path(custom).is_file() else None
    spec = importlib.util.find_spec("nudenet")
    if spec is None or not spec.origin:
        return None
    p = Path(spec.origin).parent / "320n.onnx"
    return p if p.is_file() else None


def _classifier_path() -> Path | None:
    candidates = [os.environ.get("NSFW_CLASSIFIER", ""),
                  str(Path(__file__).resolve().parent.parent / "models" / CLASSIFIER_FILE),
                  f"/app/models/{CLASSIFIER_FILE}"]
    for c in candidates:
        if c and Path(c).is_file():
            return Path(c)
    return None


def cpu_limit() -> int:
    """CPUs this container may really use. os.cpu_count() reports the HOST
    (often 32+ on Railway), which would make the models start too many threads
    and starve the event loop that deletes posts."""
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()[:2]
        if quota != "max":
            return max(1, int(int(quota) / int(period)))
    except (OSError, ValueError):
        pass
    try:
        return len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        return os.cpu_count() or 1


def model_threads() -> int:
    """Leave one core to the event loop (instant text rules and deletions)."""
    return max(1, min(4, cpu_limit() - 1))


def models_present() -> int:
    """How many of the two model files are installed (without loading them)."""
    return int(_detector_path() is not None) + int(_classifier_path() is not None)


class Engine:
    """Lazily loaded, thread-safe model pair. Call from a worker thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._det = None
        self._cls = None
        self._loaded = False
        self.error = ""

    def available(self) -> bool:
        """Cheap check (does not load anything): libraries and the detector model exist."""
        if self._loaded:
            return self._det is not None
        return all(importlib.util.find_spec(m) for m in ("onnxruntime", "cv2", "numpy")) \
            and _detector_path() is not None

    @property
    def models(self) -> int:
        return int(self._det is not None) + int(self._cls is not None)

    def load(self) -> bool:
        with self._lock:
            if self._loaded:
                return self._det is not None
            self._loaded = True
            try:
                import onnxruntime as ort

                opts = ort.SessionOptions()
                opts.intra_op_num_threads = model_threads()
                opts.inter_op_num_threads = 1
                opts.log_severity_level = 3
                det = _detector_path()
                if det is None:
                    self.error = "nudenet model not found"
                    return False
                self._det = ort.InferenceSession(str(det), opts, providers=["CPUExecutionProvider"])
                cls = _classifier_path()
                if cls is not None:
                    self._cls = ort.InferenceSession(str(cls), opts, providers=["CPUExecutionProvider"])
                log.info("NSFW models loaded: detector=%s classifier=%s", det.name, cls.name if cls else "-")
            except Exception as e:  # noqa: BLE001 - a broken model must never take the bot down
                self.error = str(e)[:200]
                self._det = self._cls = None
                log.warning("NSFW models unavailable: %s", e)
            return self._det is not None

    def score(self, img) -> Score:
        return self.score_many([img])[0]

    def score_many(self, imgs: list) -> list[Score]:
        if not imgs or not self.load():
            return [Score() for _ in imgs]
        parts = self._detect(imgs)
        probs = self._classify(imgs) if self._cls is not None else [None] * len(imgs)
        return [fuse(p, c) for p, c in zip(parts, probs, strict=True)]

    # NudeNet pre/post-processing, vectorised (same maths as the package).
    def _detect(self, imgs: list) -> list[dict[str, float]]:
        import cv2
        import numpy as np

        blobs = []
        for img in imgs:
            side = max(img.shape[:2])
            padded = cv2.copyMakeBorder(img, 0, side - img.shape[0], 0, side - img.shape[1], cv2.BORDER_CONSTANT)
            blobs.append(cv2.dnn.blobFromImage(padded, 1 / 255.0, (320, 320), (0, 0, 0), swapRB=True, crop=False))
        out = self._det.run(None, {self._det.get_inputs()[0].name: np.vstack(blobs)})[0]
        results = []
        for j in range(out.shape[0]):
            rows = out[j].T  # (anchors, 4 box + 18 classes)
            cls_scores = rows[:, 4:]
            best = cls_scores.max(axis=1)
            keep = np.nonzero(best >= 0.2)[0]
            found: dict[str, float] = {}
            if keep.size:
                xywh = rows[keep, :4]
                boxes = np.column_stack([xywh[:, 0] - xywh[:, 2] / 2, xywh[:, 1] - xywh[:, 3] / 2,
                                         xywh[:, 2], xywh[:, 3]]).tolist()
                scores = best[keep].astype(float).tolist()
                ids = cls_scores[keep].argmax(axis=1)
                for i in np.array(cv2.dnn.NMSBoxes(boxes, scores, 0.25, 0.45)).flatten():
                    name = PARTS[int(ids[i])]
                    found[name] = max(found.get(name, 0.0), scores[i])
            results.append(found)
        return results

    def _classify(self, imgs: list) -> list[dict[str, float]]:
        import cv2
        import numpy as np

        batch = np.stack([cv2.cvtColor(cv2.resize(img, (224, 224), interpolation=cv2.INTER_LINEAR),
                                       cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0 for img in imgs])
        out = self._cls.run(None, {self._cls.get_inputs()[0].name: batch})[0]
        return [dict(zip(CLASSES, map(float, row), strict=True)) for row in out]


engine = Engine()
