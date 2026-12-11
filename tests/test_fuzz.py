"""Fuzzing gate (short run; `python tools/fuzz.py --rounds 200000` for a long one).
Fixed seeds, so a failure is reproducible."""
import importlib.util
import random
from pathlib import Path

import pytest

from bot.storage import Store

spec = importlib.util.spec_from_file_location("fuzz", Path(__file__).parent.parent / "tools" / "fuzz.py")
fuzz = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fuzz)


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "fuzz.db")


def test_disguised_raids_are_still_caught(store):
    rounds = 3000
    missed = fuzz.run_bypass(store, rounds, random.Random(11))
    assert len(missed) / rounds < 0.03, missed[:5]  # measured: ~2.4% (only 3-4 stacked disguises)
    # one disguise at a time: everything must be caught
    rng = random.Random(5)
    for seed in fuzz.SEEDS:
        for _ in range(40):
            text = fuzz.disguise(seed, rng, 1)
            assert not fuzz.run_bypass_one(store, text), (seed, text)


def test_random_text_never_crashes_or_stalls(store):
    worst, text = fuzz.run_junk(store, 2000, random.Random(12))
    assert worst < 0.15, f"{worst * 1000:.0f} ms on {text[:80]!r}"
    for evil in (" " * 20000, "a." * 10000, ". " * 10000, "@" * 20000, "ـ" * 20000, "1 " * 10000, "x" * 50000,
                 "​" * 20000, "( " * 10000, "a," * 10000, "a " * 10000, "t.m " * 5000):
        worst, _ = fuzz.run_junk_one(store, evil)
        assert worst < 0.15, (evil[:10], worst)


def test_random_messages_never_crash(store):
    assert fuzz.run_messages(store, 2000, random.Random(13)) > 1000


def test_corrupted_files_never_crash():
    assert fuzz.run_files(60, random.Random(14)) == 60
