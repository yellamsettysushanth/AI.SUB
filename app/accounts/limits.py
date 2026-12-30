"""Slows down anyone who tries too often. Kept in memory, because the app runs as one process."""
import threading
import time
from collections import deque

from ..errors import AppError


class RateLimiter:
    def __init__(self):
        self._hits: dict[tuple, deque] = {}
        self._lock = threading.Lock()

    def check(self, action: str, who: str, most: int, seconds: int):
        now, key = time.monotonic(), (action, who, seconds)
        with self._lock:
            if len(self._hits) > 20000:
                self._hits = {k: v for k, v in self._hits.items() if v and now - v[-1] < k[2]}
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= seconds:
                hits.popleft()
            if len(hits) >= most:
                wait = int(seconds - (now - hits[0])) + 1
                text = f"{wait} seconds" if wait < 90 else f"{round(wait / 60)} minutes"
                raise AppError("too_many_requests", f"Too many attempts. Try again in {text}.", 429, {"retry_after": wait})
            hits.append(now)
