"""Live monitoring and server status.

Every minute the monitor checks what would silently weaken protection and
tells the owners at once (and again when it is fixed):
* the bot is slow to delete, or its event loop is overloaded;
* Telegram delivers posts late (webhook trouble);
* Telegram refuses deletions (rights lost, bot removed…);
* the media worker crashed, hung or stopped answering (porn / OCR checks off);
* memory is nearly full; the save queue is backed up.

status() gathers live server numbers (RAM, CPU, disk, queues, worker) for
the panel's "Server status" page. Linux cgroup files are read directly, so
the numbers are the container's real limits, not the host's.
"""
from __future__ import annotations

import asyncio
import logging
import os
import shutil
import sys
import time
from collections import deque
from pathlib import Path

from . import media_jobs, nsfw
from .i18n import t
from .icons import ic
from .metrics import metrics
from .workers import pool

log = logging.getLogger(__name__)
CHECK_EVERY = 60
REPEAT_AFTER = 1800  # a problem that persists is re-announced every 30 minutes
LIMITS = {"react_ms": 2000, "loop_ms": 500, "lag_s": 20, "refused": 3, "ram": 0.85, "queue": 5000}


# ------------------------------------------------------------------ readers
def _read(path: str) -> str | None:
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def rss(pid: int | str = "self") -> int:
    for line in (_read(f"/proc/{pid}/status") or "").splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) * 1024
    return 0


def memory() -> tuple[int, int]:
    """(used, limit) bytes for the container (cgroup v2/v1), else the machine."""
    cur, mx = _read("/sys/fs/cgroup/memory.current"), _read("/sys/fs/cgroup/memory.max")
    if cur is None:
        cur, mx = _read("/sys/fs/cgroup/memory/memory.usage_in_bytes"), _read("/sys/fs/cgroup/memory/memory.limit_in_bytes")
    info = {}
    for line in (_read("/proc/meminfo") or "").splitlines():
        k, _, v = line.partition(":")
        if v.strip():
            info[k] = int(v.split()[0]) * 1024
    total = info.get("MemTotal", 0)
    if cur is not None and cur.isdigit():
        limit = int(mx) if mx and mx.isdigit() and int(mx) < (1 << 60) else total
        return int(cur), min(limit, total) if total else limit
    return total - info.get("MemAvailable", total), total


class CpuMeter:
    """CPU use since the previous sample, as % of the CPUs this container may use."""

    def __init__(self) -> None:
        self._last: tuple[float, float] | None = None
        self.percent: float | None = None

    @staticmethod
    def _used() -> float:
        for line in (_read("/sys/fs/cgroup/cpu.stat") or "").splitlines():
            if line.startswith("usage_usec"):
                return int(line.split()[1]) / 1e6
        tm = os.times()
        return tm.user + tm.system + tm.children_user + tm.children_system

    def sample(self) -> float | None:
        now, used = time.monotonic(), self._used()
        if self._last is not None and now - self._last[0] > 0.2:
            self.percent = max(0.0, min(100.0, 100 * (used - self._last[1]) / ((now - self._last[0]) * nsfw.cpu_limit())))
        self._last = (now, used)
        return self.percent


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f}{unit}" if unit in ("B", "KB", "MB") else f"{n:.1f}{unit}"
        n /= 1024
    return str(n)


def span(seconds: float, lang: str) -> str:
    h, m = int(seconds // 3600), int(seconds % 3600 // 60)
    d, h = divmod(h, 24)
    unit = ("ي", "س", "د") if lang == "ar" else ("d", "h", "m")
    return (f"{d}{unit[0]} " if d else "") + f"{h}{unit[1]} {m}{unit[2]}"


def _ms(v: float | None) -> str:
    if v is None:
        return "-"
    return f"{v:.0f}ms" if v < 1000 else f"{v / 1000:.1f}s"


# ------------------------------------------------------------------ monitor
class Monitor:
    def __init__(self, guard) -> None:
        self.guard = guard
        self.cpu = CpuMeter()
        self.active: dict[str, float] = {}  # problem -> when it was last announced
        self.history: deque[tuple[float, str]] = deque(maxlen=10)
        self.worker: dict | None = None  # last answer of the worker's health probe
        self.worker_checked = 0.0
        self._restarts_seen = 0
        self.started = time.time()

    async def loop_lag(self) -> None:
        """How late the event loop wakes up: >0.5s means deletions are queuing."""
        while True:
            t0 = time.perf_counter()
            await asyncio.sleep(0.5)
            metrics.add("loop_ms", max(0.0, (time.perf_counter() - t0 - 0.5) * 1000))

    async def run(self) -> None:
        lag = asyncio.create_task(self.loop_lag())
        try:
            while True:
                await asyncio.sleep(CHECK_EVERY)
                try:
                    await self.check()
                except Exception:  # noqa: BLE001 - the monitor must never stop
                    log.exception("Monitor check failed")
        finally:
            lag.cancel()

    async def probe_worker(self) -> dict | None:
        try:
            self.worker = await pool.run(media_jobs.status, timeout=20)
        except Exception as e:  # noqa: BLE001
            log.warning("Media worker probe failed: %s", e)
            self.worker = None
        self.worker_checked = time.time()
        return self.worker

    def problems(self) -> dict[str, tuple[str, dict]]:
        """Current problems: key -> (i18n key, values)."""
        out: dict[str, tuple[str, dict]] = {}
        react = metrics.recent("react_ms", 300)
        if len(react) >= 3 and sorted(react)[int(len(react) * 0.9)] > LIMITS["react_ms"]:
            out["slow"] = ("mon.slow", {"v": _ms(sorted(react)[int(len(react) * 0.9)])})
        loop = metrics.recent("loop_ms", 120)
        if len(loop) >= 10 and sorted(loop)[int(len(loop) * 0.9)] > LIMITS["loop_ms"]:
            out["loop"] = ("mon.loop", {"v": _ms(sorted(loop)[int(len(loop) * 0.9)])})
        lag = metrics.recent("lag_s", 300)
        if len(lag) >= 3 and sorted(lag)[len(lag) // 2] > LIMITS["lag_s"]:
            out["lag"] = ("mon.lag", {"v": f"{sorted(lag)[len(lag) // 2]:.0f}s"})
        refused = [e for e in metrics.last_errors if time.time() - e[0] < 300]
        if len(refused) >= LIMITS["refused"]:
            out["refused"] = ("mon.refused", {"n": len(refused), "r": refused[-1][2][:150]})
        used, limit = memory()
        if limit and used / limit >= LIMITS["ram"]:
            out["ram"] = ("mon.ram", {"u": human(used), "l": human(limit), "p": round(100 * used / limit)})
        q = self.guard.store._queue.qsize() if self.guard.store._queue is not None else 0
        if q > LIMITS["queue"]:
            out["queue"] = ("mon.queue", {"n": q})
        return out

    async def check(self) -> None:
        g = self.guard
        if not g.store.settings["flags"]["live_monitor"]:
            return
        self.cpu.sample()
        found = self.problems()
        if _media_wanted(g):
            if await self.probe_worker() is None:
                found["worker_down"] = ("mon.worker_down", {})
        if pool.restarts > self._restarts_seen:  # an event, not a state: announce once
            self._restarts_seen = pool.restarts
            found["worker"] = ("mon.worker", {"n": pool.restarts, "r": pool.last_error})
        now = time.time()
        for key, (msg, kw) in found.items():
            if now - self.active.get(key, 0) >= REPEAT_AFTER:
                self.active[key] = now
                self.history.append((now, key))
                await g.notify_owners(lambda lg, msg=msg, kw=kw: f"{ic('warn')} {t(lg, 'mon.title')}\n" + t(lg, msg, **kw))
        for key in [k for k in self.active if k not in found]:
            del self.active[key]
            if key == "worker":
                continue
            await g.notify_owners(lambda lg, key=key: f"{ic('ok')} {t(lg, 'mon.title')}\n" +
                                  t(lg, "mon.ok", x=t(lg, _LABEL.get(key, key))))

    # ---------------------------------------------------------------- status
    def status(self) -> dict:
        g = self.guard
        used, limit = memory()
        wpids = pool.pids()
        db = g.cfg.db_path
        db_size = sum(p.stat().st_size for p in (db, Path(str(db) + "-wal")) if p.exists())
        try:
            disk = shutil.disk_usage(db.parent)
        except OSError:
            disk = None
        loop = metrics.recent("loop_ms", 120)
        try:
            tasks = len(asyncio.all_tasks())
        except RuntimeError:  # called outside the event loop
            tasks = 0
        from . import scanner, sentinel

        return {
            "ram_used": used, "ram_limit": limit, "rss_bot": rss(),
            "rss_worker": sum(rss(p) for p in wpids) if wpids else (self.worker or {}).get("rss", 0),
            "cpu": self.cpu.sample(), "cpus": nsfw.cpu_limit(),
            "loop_ms": max(loop) if loop else None, "tasks": tasks,
            "disk_used": disk.used if disk else 0, "disk_total": disk.total if disk else 0, "db": db_size,
            "worker_alive": bool(wpids) or (pool.mode == "thread" and pool.jobs > 0),
            "jobs": pool.jobs, "restarts": pool.restarts, "models": nsfw.models_present(),
            "ocr": sentinel.ocr_available(), "scans": scanner._inflight,
            "queue": g.store._queue.qsize() if g.store._queue is not None else 0,
            "gate": getattr(g, "gate", None).waiting if getattr(g, "gate", None) else 0,
            "delete": metrics.summary("delete_ms"), "ok": metrics.counts["delete_ok"],
            "bad": metrics.counts["delete_failed"], "uptime": time.time() - self.started,
            "webhook": bool(g.cfg.webhook_base), "py": sys.version.split()[0],
        }

    def render(self, lang: str) -> str:
        s = self.status()
        pct = round(100 * s["ram_used"] / s["ram_limit"]) if s["ram_limit"] else 0
        line = "━━━━━━━━━━━━━━"
        cpu = "…" if s["cpu"] is None else f"{s['cpu']:.0f}"
        rows = [
            f"{ic('perf')} {t(lang, 'st.title')}", line,
            f"{ic.plain('stats')} " + t(lang, "st.ram", u=human(s["ram_used"]), l=human(s["ram_limit"]), p=pct),
            "   " + t(lang, "st.ram_proc", b=human(s["rss_bot"]), w=human(s["rss_worker"]) if s["rss_worker"] else "-"),
            f"{ic.plain('advanced')} " + t(lang, "st.cpu", p=cpu, n=s["cpus"]),
            f"{ic.plain('clock')} " + t(lang, "st.loop", v=_ms(s["loop_ms"]), n=s["tasks"]),
            f"{ic.plain('backup')} " + t(lang, "st.disk", u=human(s["disk_used"]), t=human(s["disk_total"]), d=human(s["db"])),
            line,
            f"{ic.plain('nsfw')} " + t(lang, "st.worker", s=t(lang, "st.worker_on" if s["worker_alive"] else "st.worker_off"),
                                       j=s["jobs"], r=s["restarts"]),
            "   " + t(lang, "st.models", m=s["models"], o=t(lang, "yes" if s["ocr"] else "no")),
            f"{ic.plain('logs')} " + t(lang, "st.queues", s=s["scans"], q=s["queue"], g=s["gate"]),
            f"{ic.plain('channels')} " + t(lang, "st.telegram", v=_ms(s["delete"][1]) if s["delete"] else "-",
                                           ok=s["ok"], bad=s["bad"]),
            f"{ic.plain('ok')} " + t(lang, "st.uptime", v=span(s["uptime"], lang),
                                     mode="webhook" if s["webhook"] else "polling", py=s["py"]),
        ]
        if self.history:
            rows += [line, t(lang, "st.alerts")]
            off = self.guard.store.settings["utc_offset"] * 3600
            rows += [f"  {time.strftime('%m-%d %H:%M', time.gmtime(ts + off))} · {t(lang, _LABEL.get(k, k))}"
                     for ts, k in list(self.history)[-5:]]
        return "\n".join(rows)


def _media_wanted(guard) -> bool:
    from . import sentinel

    f = guard.store.settings["flags"]
    return (f["block_nsfw"] and nsfw.engine.available()) or (f["ocr_images"] and sentinel.ocr_available())


_LABEL = {"slow": "mon.l_slow", "loop": "mon.l_loop", "lag": "mon.l_lag", "refused": "mon.l_refused",
          "ram": "mon.l_ram", "queue": "mon.l_queue", "worker": "mon.l_worker", "worker_down": "mon.l_worker"}
