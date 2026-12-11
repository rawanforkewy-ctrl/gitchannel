"""Tests run media jobs in a thread (so models can be replaced by fakes);
one test exercises the real separate process explicitly."""
import os

os.environ.setdefault("MEDIA_WORKERS", "thread")
