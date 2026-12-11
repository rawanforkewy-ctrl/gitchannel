"""In-memory performance metrics: rolling samples per measurement, so the
panel can show medians and 95th percentiles of how fast the bot reacts.
Nothing here touches the disk; it resets on restart."""
from __future__ import annotations

import time
from collections import Counter, defaultdict, deque


class Metrics:
    def __init__(self, size: int = 1000) -> None:
        self._s: defaultdict[str, deque[float]] = defaultdict(lambda: deque(maxlen=size))
        self._t: defaultdict[str, deque[float]] = defaultdict(lambda: deque(maxlen=size))  # when each sample was taken
        self.hits: Counter[str] = Counter()  # verdict code -> deletions since start
        self.counts: Counter[str] = Counter()
        self.last_errors: deque[tuple[float, int, str]] = deque(maxlen=20)  # refused deletions
        self.started = time.time()

    def add(self, name: str, value: float) -> None:
        self._s[name].append(value)
        self._t[name].append(time.monotonic())

    def recent(self, name: str, seconds: float) -> list[float]:
        """Samples of the last `seconds` (for alerts: old slowness is not news)."""
        since = time.monotonic() - seconds
        return [v for v, ts in zip(self._s.get(name, ()), self._t.get(name, ()), strict=False) if ts >= since]

    def bump(self, name: str, n: int = 1) -> None:
        self.counts[name] += n

    def summary(self, name: str) -> tuple[int, float, float, float] | None:
        """(count, median, p95, max) of the last samples, or None."""
        data = self._s.get(name)
        if not data:
            return None
        xs = sorted(data)
        n = len(xs)
        return n, xs[n // 2], xs[min(n - 1, int(n * 0.95))], xs[-1]

    def reset(self) -> None:
        self._s.clear()
        self._t.clear()
        self.hits.clear()
        self.counts.clear()
        self.last_errors.clear()
        self.started = time.time()


metrics = Metrics()
