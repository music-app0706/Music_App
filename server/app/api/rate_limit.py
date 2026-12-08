"""A per-IP limit on how often someone can make playlists.

Every build calls ListenBrainz, and most call Gemini, which costs money.
Without a limit, a bot could run up the Gemini bill or get us blocked by
ListenBrainz.

The last hour of builds for each IP is kept in memory. That works because
the API runs as a single process (see app/sources/http.py). It empties
when the API restarts, which is fine for a limit.

Behind Caddy, every request comes from Caddy's address. uvicorn needs
--proxy-headers --forwarded-allow-ips='*' to see the real one, or
everyone shares one limit.
"""

import threading
import time
from collections import deque

from fastapi import Request

WINDOW_SECONDS = 60 * 60
# Forget IPs with no recent builds once this many are remembered.
MAX_REMEMBERED = 10_000


class RateLimiter:
    def __init__(self, window: float = WINDOW_SECONDS):
        self.window = window
        self._builds: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, limit: int) -> float | None:
        """Count one build for key if it's allowed.

        Returns None when it's allowed, or the seconds until the next one is.
        A limit of 0 or less turns the limit off.
        """
        if limit <= 0:
            return None
        now = time.monotonic()
        with self._lock:
            if len(self._builds) >= MAX_REMEMBERED:
                self._forget_old(now)
            builds = self._builds.setdefault(key, deque())
            while builds and now - builds[0] >= self.window:
                builds.popleft()
            if len(builds) >= limit:
                return self.window - (now - builds[0])
            builds.append(now)
            return None

    def _forget_old(self, now: float) -> None:
        for key in [
            k for k, b in self._builds.items() if not b or now - b[-1] >= self.window
        ]:
            del self._builds[key]

    def reset(self) -> None:
        with self._lock:
            self._builds.clear()


playlist_limiter = RateLimiter()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
