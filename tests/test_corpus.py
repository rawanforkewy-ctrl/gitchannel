"""Quality gate: the labelled corpus must stay 100% caught with zero clean
posts deleted, and fast. Add every new raid or false alarm you meet to
tests/corpus/*.jsonl so it can never come back."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("evaluate", Path(__file__).parent.parent / "tools" / "evaluate.py")
evaluate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluate)


def test_corpus_quality_gate():
    r = evaluate.run()
    assert r["false_positives"] == [], r["false_positives"]
    assert r["missed"] == [], r["missed"]
    assert r["bad"] >= 30 and r["clean"] >= 28
    assert r["latency_us"]["p95"] < 2000  # generous for slow CI machines; ~60µs on a laptop
