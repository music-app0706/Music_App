import httpx
import pytest

from app.config import settings
from app.sources import http, listenbrainz


@pytest.fixture
def sent_headers(monkeypatch):
    sent = []

    def fake_request(method, url, params=None, json=None, headers=None, timeout=None):
        sent.append(headers)
        return httpx.Response(200, json=[], request=httpx.Request(method, url))

    monkeypatch.setattr(http.httpx, "request", fake_request)
    return sent


def test_token_is_sent_when_set(sent_headers, monkeypatch):
    monkeypatch.setattr(settings, "listenbrainz_token", "abc")
    listenbrainz.artist_top_recordings("some-mbid")
    assert sent_headers[0]["Authorization"] == "Token abc"


def test_no_auth_header_without_a_token(sent_headers, monkeypatch):
    monkeypatch.setattr(settings, "listenbrainz_token", "")
    listenbrainz.artist_top_recordings("some-mbid")
    assert "Authorization" not in sent_headers[0]
