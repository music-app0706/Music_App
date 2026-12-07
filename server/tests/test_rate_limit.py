import pytest

from app.api import rate_limit
from app.api.rate_limit import RateLimiter


@pytest.fixture
def clock(monkeypatch):
    """A clock the test moves by hand."""

    class Clock:
        now = 1000.0

    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: Clock.now)
    return Clock


def test_allows_up_to_the_limit(clock):
    limiter = RateLimiter(window=3600)
    assert [limiter.check("ip", limit=3) for _ in range(3)] == [None, None, None]


def test_blocks_after_the_limit_and_says_how_long(clock):
    limiter = RateLimiter(window=3600)
    limiter.check("ip", limit=2)
    clock.now += 600
    limiter.check("ip", limit=2)

    # The first build leaves the window 3000s from now.
    assert limiter.check("ip", limit=2) == 3000


def test_old_builds_stop_counting(clock):
    limiter = RateLimiter(window=3600)
    limiter.check("ip", limit=1)
    clock.now += 3600
    assert limiter.check("ip", limit=1) is None


def test_a_blocked_try_does_not_count(clock):
    limiter = RateLimiter(window=3600)
    limiter.check("ip", limit=1)
    for _ in range(5):
        limiter.check("ip", limit=1)
    clock.now += 3600
    assert limiter.check("ip", limit=1) is None


def test_each_ip_has_its_own_limit(clock):
    limiter = RateLimiter(window=3600)
    limiter.check("one", limit=1)
    assert limiter.check("two", limit=1) is None
    assert limiter.check("one", limit=1) is not None


def test_zero_turns_the_limit_off(clock):
    limiter = RateLimiter(window=3600)
    assert all(limiter.check("ip", limit=0) is None for _ in range(100))


def test_forgets_quiet_ips_when_full(clock, monkeypatch):
    monkeypatch.setattr(rate_limit, "MAX_REMEMBERED", 2)
    limiter = RateLimiter(window=3600)
    limiter.check("old", limit=5)
    clock.now += 3600
    limiter.check("recent", limit=5)
    limiter.check("new", limit=5)
    assert set(limiter._builds) == {"recent", "new"}
