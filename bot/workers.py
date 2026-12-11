"""The media worker: a separate, low-priority process for everything heavy
(decoding pictures and videos, the porn models, OCR).

Why a separate process:
* priority: it runs "niced", so during a raid the operating system always
  gives the CPU to the main process first: deletions are never slowed by a
  picture being analysed;
* isolation: a crafted file that crashes the decoder, eats all memory or
  hangs it only kills the worker. It is restarted, the bot keeps deleting,
  and the owners are told (see monitor.py).

MEDIA_WORKERS=thread runs the same jobs in a thread instead (tests, or a
platform without process support).
"""
from __future__ import annotations

import asyncio
import concurrent.futures as cf
import logging
import multiprocessing as mp
import os
import time

from .metrics import metrics

log = logging.getLogger(__name__)
JOB_TIMEOUT = 60.0  # one picture/video; a stuck decoder is killed after this


class WorkerError(RuntimeError):
    pass


def _init_worker() -> None:
    try:
        os.nice(10)  # the main process (deletions) always wins the CPU
    except OSError:
        pass
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")  # tesseract: one core
    from . import nsfw

    if nsfw.engine.available():
        nsfw.engine.load()  # load the models once, before the first picture arrives


class MediaPool:
    def __init__(self) -> None:
        self.mode = os.environ.get("MEDIA_WORKERS", "process")
        self._ex: cf.Executor | None = None
        self._busy: asyncio.Semaphore | None = None  # one job at a time: the timeout then measures the job itself
        self._loop = None
        self.restarts = 0
        self.last_error = ""
        self.last_restart = 0.0
        self.jobs = 0

    def _make(self) -> cf.Executor:
        if self.mode == "thread":
            return cf.ThreadPoolExecutor(max_workers=1, thread_name_prefix="media")
        return cf.ProcessPoolExecutor(max_workers=1, mp_context=mp.get_context("spawn"), initializer=_init_worker)

    def start(self) -> None:
        if self._ex is None:
            self._ex = self._make()

    def _gate(self) -> asyncio.Semaphore:
        loop = asyncio.get_running_loop()
        if self._busy is None or self._loop is not loop:
            self._busy, self._loop = asyncio.Semaphore(1), loop
        return self._busy

    async def run(self, fn, *args, timeout: float = JOB_TIMEOUT):
        async with self._gate():
            self.start()
            loop = asyncio.get_running_loop()
            t0 = time.perf_counter()
            try:
                result = await asyncio.wait_for(loop.run_in_executor(self._ex, fn, *args), timeout)
            except cf.process.BrokenProcessPool as e:
                self._restart(f"worker crashed: {e}")
                raise WorkerError(self.last_error) from e
            except asyncio.TimeoutError as e:
                self._restart(f"job took over {timeout:.0f}s")
                raise WorkerError(self.last_error) from e
            self.jobs += 1
            metrics.add("job_ms", (time.perf_counter() - t0) * 1000)
            return result

    def _restart(self, why: str) -> None:
        ex, self._ex = self._ex, None
        self.restarts += 1
        self.last_error, self.last_restart = why, time.time()
        metrics.bump("worker_restarts")
        log.error("Media worker restarted: %s", why)
        if isinstance(ex, cf.ProcessPoolExecutor):
            for p in list((getattr(ex, "_processes", None) or {}).values()):
                try:
                    p.kill()
                except (OSError, AttributeError):
                    pass
        if ex is not None:
            ex.shutdown(wait=False, cancel_futures=True)

    def pids(self) -> list[int]:
        procs = getattr(self._ex, "_processes", None) or {}
        return [p.pid for p in procs.values() if p.is_alive()]

    def shutdown(self) -> None:
        if self._ex is not None:
            self._ex.shutdown(wait=False, cancel_futures=True)
            self._ex = None


pool = MediaPool()
