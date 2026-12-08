import json
import logging
import threading
import time
from urllib.parse import urlsplit

import httpx

logger = logging.getLogger(__name__)

USER_AGENT = "MusicApp/0.1 (https://github.com/music-app0706/Music_App)"

MAX_RETRIES = 3
# MusicBrainz allows about 1 request per second, and a 429 or 503 means
# "slow down", so retries back off 1s, 2s, 4s. Tests that replay recorded
# responses set both to 0 (see tests/conftest.py).
MIN_INTERVAL = 1.0
RETRY_BACKOFF = 1.0
THROTTLED_HOSTS = {"musicbrainz.org"}

CACHE_TTL = 7 * 24 * 60 * 60
MAX_CACHE_ENTRIES = 5000

_MISSING = object()
_cache: dict[str, tuple[float, dict | list | None]] = {}
_next_slot: dict[str, float] = {}
_lock = threading.Lock()


def reset() -> None:
    with _lock:
        _cache.clear()
        _next_slot.clear()


def _cache_key(method: str, url: str, params: dict | None, body: dict | None) -> str:
    return json.dumps([method, url, params, body], sort_keys=True)


def _from_cache(key: str):
    with _lock:
        saved = _cache.get(key)
        if saved is None:
            return _MISSING
        saved_at, answer = saved
        if time.monotonic() - saved_at >= CACHE_TTL:
            del _cache[key]
            return _MISSING
        return answer


def _save(key: str, answer: dict | list | None) -> None:
    with _lock:
        if len(_cache) >= MAX_CACHE_ENTRIES:
            _cache.pop(next(iter(_cache)))
        _cache[key] = (time.monotonic(), answer)


def _wait_for_turn(host: str | None) -> None:
    if host not in THROTTLED_HOSTS:
        return
    with _lock:
        now = time.monotonic()
        slot = max(now, _next_slot.get(host, 0.0))
        _next_slot[host] = slot + MIN_INTERVAL
    if slot > now:
        time.sleep(slot - now)


def _request(method: str, url: str, params: dict | None = None, body: dict | None = None, headers: dict | None = None) -> dict | list | None:
    key = _cache_key(method, url, params, body)
    answer = _from_cache(key)
    if answer is not _MISSING:
        return answer

    host = urlsplit(url).hostname
    all_headers = {"User-Agent": USER_AGENT} | (headers or {})

    for attempt in range(MAX_RETRIES + 1):
        _wait_for_turn(host)
        response = httpx.request(method, url, params=params, json=body, headers=all_headers, timeout=10)

        if response.status_code in (429, 503) and attempt < MAX_RETRIES:
            time.sleep(RETRY_BACKOFF * 2 ** attempt)
            continue

        response.raise_for_status()
        # A 204 means "not ready yet", like a new user's stats, so ask again next time
        if response.status_code == 204:
            return None
        try:
            answer = response.json()
        except ValueError as e:
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_BACKOFF * 2 ** attempt)
                continue
            logger.warning("Giving up on %s: the answer was not JSON", url)
            raise httpx.DecodingError(f"Answer was not JSON: {url}", request=response.request) from e
        _save(key, answer)
        return answer


def get(url: str, params: dict | None = None, headers: dict | None = None) -> dict | list | None:
    return _request("GET", url, params=params, headers=headers)


def post(url: str, json: dict, headers: dict | None = None) -> dict | list | None:
    return _request("POST", url, body=json, headers=headers)
