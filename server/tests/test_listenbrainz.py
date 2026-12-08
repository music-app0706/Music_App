import httpx
import pytest

from app.config import settings
from app.sources import http, listenbrainz


class FakeListenBrainz:
    def __init__(self):
        self.answer = []
        self.status = 200
        self.sent = []

    def request(self, method, url, params=None, json=None, headers=None, timeout=None):
        self.sent.append({"params": params, "json": json, "headers": headers})
        return httpx.Response(self.status, json=self.answer, request=httpx.Request(method, url))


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


def test_tag_radio_asks_for_any_of_the_tags(api):
    listenbrainz.tag_radio(["shoegaze", "dream pop"])
    assert api.sent[0]["params"] == {
        "tag": ["shoegaze", "dream pop"],
        "operator": "or",
        "pop_begin": 0,
        "pop_end": 100,
        "count": listenbrainz.RADIO_SONGS,
    }


def test_tag_radio_returns_its_songs(api):
    api.answer = [{"recording_mbid": "r1", "tag_count": 9}]
    assert listenbrainz.tag_radio(["shoegaze"]) == [{"recording_mbid": "r1", "tag_count": 9}]


def test_tag_radio_without_tags_makes_no_call(api):
    assert listenbrainz.tag_radio([]) == []
    assert api.sent == []


def test_recording_artists_takes_the_first_credited_artist(api):
    api.answer = {
        "r1": {"artist": {"artists": [{"artist_mbid": "budd"}, {"artist_mbid": "eno"}]}},
        "r2": {"artist": {}},
    }
    assert listenbrainz.recording_artists(["r1", "r2"]) == {"r1": "budd"}


def test_recording_artists_asks_for_every_song_in_one_call(api):
    listenbrainz.recording_artists(["r1", "r2"])
    assert len(api.sent) == 1
    assert api.sent[0]["params"] == {"recording_mbids": "r1,r2", "inc": "artist"}


def test_no_songs_means_no_call(api):
    assert listenbrainz.recording_artists([]) == {}
    assert api.sent == []


def test_user_without_stats_has_no_artists(api):
    api.status = 204
    assert listenbrainz.user_top_artists("new-user") == []


def test_unknown_user_is_an_error(api):
    api.status = 404
    with pytest.raises(httpx.HTTPStatusError):
        listenbrainz.user_top_artists("nobody")


def test_artist_names_come_from_musicbrainz(api):
    api.answer = [{"artist_mbid": "kanye", "name": "Ye"}]
    assert listenbrainz.artist_names(["kanye"]) == {"kanye": "Ye"}


def test_artist_names_asks_for_every_artist_in_one_call(api):
    listenbrainz.artist_names(["a", "b"])
    assert len(api.sent) == 1
    assert api.sent[0]["params"] == {"artist_mbids": "a,b"}


def test_artist_names_without_artists_makes_no_call(api):
    assert listenbrainz.artist_names([]) == {}
    assert api.sent == []


def test_lookup_songs_sends_each_artist_and_title(api):
    listenbrainz.lookup_songs([("Radiohead", "Weird Fishes"), ("Burial", "Archangel")])
    assert len(api.sent) == 1
    assert api.sent[0]["json"] == {
        "recordings": [
            {"artist_name": "Radiohead", "recording_name": "Weird Fishes"},
            {"artist_name": "Burial", "recording_name": "Archangel"},
        ]
    }


def test_lookup_songs_keeps_every_credit_and_leaves_out_misses(api):
    api.answer = [
        {"index": 0, "artist_mbids": ["daft-punk", "pharrell"]},
        {"index": 1, "artist_name_arg": "Nobody"},
    ]
    songs = [("Daft Punk", "Get Lucky"), ("Nobody", "Nothing")]
    assert listenbrainz.lookup_songs(songs) == [["daft-punk", "pharrell"]]


def test_lookup_songs_without_songs_makes_no_call(api):
    assert listenbrainz.lookup_songs([]) == []
    assert api.sent == []
