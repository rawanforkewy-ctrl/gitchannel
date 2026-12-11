"""Tiny jobs for the real media-worker process tests (importable in a child)."""
import os
import time


def crash():
    os._exit(1)  # a decoder segfault / out-of-memory kill looks like this


def hang():
    time.sleep(30)


def pid():
    return os.getpid()
