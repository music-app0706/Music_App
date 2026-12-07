import httpx
import pytest

from app.config import settings
from app.sources import http, listenbrainz


class FakeListenBrainz:
    def __init__(self):
        self.answer = []
        self.sent = []

    def request(self, method, url, params=None, json=None, headers=None, timeout=None):
        self.sent.append({"params": params, "headers": headers})
        return httpx.Response(200, json=self.answer, request=httpx.Request(method, url))


@pytest.fixture
def api(monkeypatch):
    fake = FakeListenBrainz()
    monkeypatch.setattr(http.httpx, "request", fake.request)
    return fake


def test_token_is_sent_when_set(api, monkeypatch):
    monkeypatch.setattr(settings, "listenbrainz_token", "abc")
    listenbrainz.artist_top_recordings("some-mbid")
    assert api.sent[0]["headers"]["Authorization"] == "Token abc"


def test_no_auth_header_without_a_token(api, monkeypatch):
    monkeypatch.setattr(settings, "listenbrainz_token", "")
    listenbrainz.artist_top_recordings("some-mbid")
    assert "Authorization" not in api.sent[0]["headers"]


def test_artist_tags_keeps_genres_and_their_votes(api):
    api.answer = [
        {
            "artist_mbid": "burial",
            "tag": {
                "artist": [
                    {"tag": "ambient", "count": 7, "genre_mbid": "g1"},
                    {"tag": "dubstep", "count": 4, "genre_mbid": "g2"},
                    {"tag": "english", "count": 1},
                ]
            },
        }
    ]
    assert listenbrainz.artist_tags(["burial"]) == {"burial": {"ambient": 7, "dubstep": 4}}


def test_artist_tags_asks_for_every_artist_in_one_call(api):
    listenbrainz.artist_tags(["a", "b"])
    assert len(api.sent) == 1
    assert api.sent[0]["params"] == {"artist_mbids": "a,b", "inc": "tag"}


def test_artist_without_tags_has_no_genres(api):
    api.answer = [{"artist_mbid": "new", "tag": {}}]
    assert listenbrainz.artist_tags(["new"]) == {"new": {}}


def test_no_artists_means_no_call(api):
    assert listenbrainz.artist_tags([]) == {}
    assert api.sent == []
