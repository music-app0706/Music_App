import httpx
import pytest

from app.sources import http

MB = "https://musicbrainz.org/ws/2/artist"
LB = "https://api.listenbrainz.org/1/popularity/artist"


class FakeNetwork:
    def __init__(self):
        self.calls = []
        self.statuses = []
        self.broken = 0
        self.sleeps = []

    def request(self, method, url, params=None, json=None, headers=None, timeout=None):
        self.calls.append({"method": method, "url": url, "params": params, "json": json, "headers": headers})
        status = self.statuses.pop(0) if self.statuses else 200
        if self.broken:
            self.broken -= 1
            return httpx.Response(status, text="<html>oops</html>", request=httpx.Request(method, url))
        return httpx.Response(status, json={"call": len(self.calls)}, request=httpx.Request(method, url))


@pytest.fixture
def network(monkeypatch):
    fake = FakeNetwork()
    monkeypatch.setattr(http.httpx, "request", fake.request)
    monkeypatch.setattr(http.time, "sleep", fake.sleeps.append)
    return fake


def test_same_request_is_fetched_once(network):
    first = http.get(MB, {"query": "Burial"})
    second = http.get(MB, {"query": "Burial"})
    assert len(network.calls) == 1
    assert second == first


def test_different_params_are_fetched_separately(network):
    http.get(MB, {"query": "Burial"})
    http.get(MB, {"query": "Four Tet"})
    assert len(network.calls) == 2


def test_param_order_does_not_matter(network):
    http.get(MB, {"query": "Burial", "limit": 5})
    http.get(MB, {"limit": 5, "query": "Burial"})
    assert len(network.calls) == 1


def test_post_body_is_part_of_the_key(network):
    http.post(LB, {"artist_mbids": ["a"]})
    http.post(LB, {"artist_mbids": ["b"]})
    assert len(network.calls) == 2


def test_token_is_not_part_of_the_key(network):
    http.get(LB, headers={"Authorization": "Token one"})
    http.get(LB, headers={"Authorization": "Token two"})
    assert len(network.calls) == 1


def test_errors_are_not_cached(network):
    network.statuses = [404]
    with pytest.raises(httpx.HTTPStatusError):
        http.get(MB, {"query": "Nobody"})
    http.get(MB, {"query": "Nobody"})
    assert len(network.calls) == 2


def test_no_content_is_cached_too(network):
    network.statuses = [204]
    assert http.get(LB) is None
    assert http.get(LB) is None
    assert len(network.calls) == 1


def test_old_answers_are_fetched_again(network, monkeypatch):
    monkeypatch.setattr(http, "CACHE_TTL", 0)
    http.get(MB, {"query": "Burial"})
    http.get(MB, {"query": "Burial"})
    assert len(network.calls) == 2


def test_oldest_answer_is_dropped_when_full(network, monkeypatch):
    monkeypatch.setattr(http, "MAX_CACHE_ENTRIES", 2)
    for n in (1, 2, 3):
        http.get(MB, {"n": n})
    http.get(MB, {"n": 3})
    http.get(MB, {"n": 1})
    assert len(network.calls) == 4


def test_only_musicbrainz_waits_between_requests(network, monkeypatch):
    monkeypatch.setattr(http, "MIN_INTERVAL", 1.0)
    http.get(LB, {"n": 1})
    http.get(LB, {"n": 2})
    assert network.sleeps == []

    http.get(MB, {"n": 1})
    http.get(MB, {"n": 2})
    assert len(network.sleeps) == 1
    assert 0 < network.sleeps[0] <= 1.0


def test_cached_answer_skips_the_wait(network, monkeypatch):
    monkeypatch.setattr(http, "MIN_INTERVAL", 1.0)
    http.get(MB, {"query": "Burial"})
    http.get(MB, {"query": "Burial"})
    assert network.sleeps == []


@pytest.mark.parametrize("status", [429, 503])
def test_slow_down_answers_are_retried(network, status):
    network.statuses = [status]
    assert http.get(LB) == {"call": 2}
    assert len(network.calls) == 2


def test_gives_up_after_max_retries(network):
    network.statuses = [503] * (http.MAX_RETRIES + 1)
    with pytest.raises(httpx.HTTPStatusError):
        http.get(MB, {"query": "Burial"})
    assert len(network.calls) == http.MAX_RETRIES + 1


def test_answer_that_is_not_json_is_retried(network):
    network.broken = 1
    assert http.get(LB) == {"call": 2}
    assert len(network.calls) == 2


def test_gives_up_when_the_answer_is_never_json(network):
    network.broken = http.MAX_RETRIES + 1
    with pytest.raises(httpx.DecodingError):
        http.get(LB)
    assert len(network.calls) == http.MAX_RETRIES + 1


def test_giving_up_is_logged(network, caplog):
    network.broken = http.MAX_RETRIES + 1
    with pytest.raises(httpx.DecodingError):
        http.get(LB)
    assert "Giving up on" in caplog.text


def test_answers_that_are_not_json_are_not_cached(network):
    network.broken = http.MAX_RETRIES + 1
    with pytest.raises(httpx.DecodingError):
        http.get(LB)
    assert http.get(LB) == {"call": http.MAX_RETRIES + 2}
