"""Measure the text rules on a labelled corpus: what is caught, what is
wrongly deleted, and how fast. Run after any change to the detectors:

    python tools/evaluate.py                       # tests/corpus/{bad,clean}.jsonl
    python tools/evaluate.py my_bad.jsonl my_clean.jsonl

Each line of a corpus file is JSON: {"text": "...", "why": "optional note",
"needs": "optional rule that is off by default"}. Default settings are used
(the same a fresh install has); a bad item's "needs" rule is switched on for
that item, and the clean corpus is checked with every such rule on, so
turning an optional rule on is known not to hit clean posts.
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aiogram.types import Message  # noqa: E402

from bot.engine import Actor, evaluate  # noqa: E402
from bot.storage import Store  # noqa: E402

CORPUS = ROOT / "tests" / "corpus"


def _load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def _message(i: int, text: str) -> Message:
    return Message.model_validate({"message_id": i, "date": int(time.time()), "text": text,
                                   "chat": {"id": -100, "type": "channel", "title": "eval"}})


def run(bad: Path = CORPUS / "bad.jsonl", clean: Path = CORPUS / "clean.jsonl") -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        store = Store(Path(tmp) / "eval.db")
        actor = Actor("anonymous")
        timings: list[float] = []
        rules: Counter[str] = Counter()
        missed, false_pos = [], []

        flags = store.settings["flags"]
        defaults = dict(flags)

        def check(i: int, item: dict, extra: set[str]):
            flags.clear()
            flags.update(defaults)
            for rule in extra:
                flags[rule] = True
            m = _message(i, item["text"])
            t0 = time.perf_counter()
            v = evaluate(m, actor, store, None)
            timings.append((time.perf_counter() - t0) * 1e6)
            return v

        bad_items, clean_items = _load(bad), _load(clean)
        optional = {item["needs"] for item in bad_items if item.get("needs")}
        for i, item in enumerate(bad_items):
            v = check(i, item, {item["needs"]} if item.get("needs") else set())
            if v:
                rules[v.code] += 1
            else:
                missed.append(item)
        for i, item in enumerate(clean_items):
            v = check(10_000 + i, item, optional)
            if v:
                false_pos.append({**item, "rule": v.code, "detail": v.detail})
        timings.sort()
        n = len(timings)
        return {
            "bad": len(bad_items), "clean": len(clean_items),
            "recall": (len(bad_items) - len(missed)) / max(1, len(bad_items)),
            "false_positive_rate": len(false_pos) / max(1, len(clean_items)),
            "missed": missed, "false_positives": false_pos, "rules": dict(rules.most_common()),
            "latency_us": {"p50": timings[n // 2], "p95": timings[min(n - 1, int(n * 0.95))], "max": timings[-1]},
        }


def main() -> int:
    args = [Path(a) for a in sys.argv[1:3]]
    report = run(*args) if len(args) == 2 else run()
    lat = report["latency_us"]
    print(f"recall {report['recall']:.1%} on {report['bad']} bad posts · "
          f"false positives {report['false_positive_rate']:.1%} on {report['clean']} clean posts")
    print(f"speed: median {lat['p50']:.0f}µs · p95 {lat['p95']:.0f}µs · max {lat['max']:.0f}µs")
    print("caught by:", ", ".join(f"{k}={v}" for k, v in report["rules"].items()))
    for item in report["missed"]:
        print("  MISSED:", item["text"][:80], "|", item.get("why", ""))
    for item in report["false_positives"]:
        print("  WRONGLY DELETED:", item["text"][:80], "->", item["rule"], item["detail"])
    return 1 if report["false_positives"] or report["missed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
