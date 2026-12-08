import httpx
import pytest

from app.engine import taste

NOTHING = taste.Taste({}, set())


@pytest.mark.parametrize("line", ["Burial - Archangel", "Burial – Archangel", "Burial — Archangel", "  Burial - Archangel  "])
def test_song_lines_split_into_artist_and_title(line):
    assert taste.split_song(line) == ("Burial", "Archangel")


def test_only_the_first_dash_splits():
    assert taste.split_song("The Beatles - Let It Be - Remastered 2009") == ("The Beatles", "Let It Be - Remastered 2009")


def test_hyphens_inside_names_do_not_split():
    assert taste.split_song("Jay-Z - 99 Problems") == ("Jay-Z", "99 Problems")


@pytest.mark.parametrize("line", ["Archangel", "Burial-Archangel", "   "])
def test_lines_without_a_spaced_dash_are_skipped(line):
    assert taste.split_song(line) is None


@pytest.fixture
def songs_api(monkeypatch):
    """Each artist's MBID is their name in lower case, "A & B" credits both,
    and nothing by "Nobody" matches. "Offline" makes its batch fail."""
    batches = []

    def fake_lookup(songs):
        batches.append(songs)
        if any(artist == "Offline" for artist, _ in songs):
            raise httpx.ConnectError("ListenBrainz is down")
        return [artist.lower().split(" & ") for artist, _ in songs if artist != "Nobody"]

    monkeypatch.setattr(taste, "lookup_songs", fake_lookup)
    monkeypatch.setattr(taste, "artist_names", lambda mbids: {mbid: mbid.title() for mbid in mbids})
    return batches


def test_seeds_lead_the_most_pasted_songs(songs_api):
    found = taste.from_songs(["Burial - Archangel", "Daft Punk - One More Time", "Daft Punk - Digital Love"])
    assert list(found.seeds.items()) == [("Daft Punk", "daft punk"), ("Burial", "burial")]


def test_on_a_tie_the_artist_pasted_first_wins(songs_api):
    found = taste.from_songs(["Burial - Archangel", "Daft Punk - One More Time"])
    assert list(found.seeds) == ["Burial", "Daft Punk"]


def test_at_most_five_seeds(songs_api):
    found = taste.from_songs([f"Artist {n} - Song" for n in range(7)])
    assert list(found.seeds) == [f"Artist {n}" for n in range(5)]
    assert len(found.known) == 7


def test_featured_artists_are_known_but_not_seeds(songs_api):
    found = taste.from_songs(["Daft Punk & Pharrell - Get Lucky"])
    assert found.seeds == {"Daft Punk": "daft punk"}
    assert found.known == {"daft punk", "pharrell"}


def test_songs_that_do_not_match_give_nothing(songs_api):
    assert taste.from_songs(["Nobody - Nothing", "not a song"]) == NOTHING


def test_songs_are_looked_up_in_batches(songs_api, monkeypatch):
    monkeypatch.setattr(taste, "METADATA_PER_CALL", 2)
    taste.from_songs([f"Artist {n} - Song" for n in range(5)])
    assert [len(batch) for batch in songs_api] == [2, 2, 1]


def test_a_failed_batch_only_loses_its_songs(songs_api, monkeypatch):
    monkeypatch.setattr(taste, "METADATA_PER_CALL", 1)
    found = taste.from_songs(["Offline - Song", "Burial - Archangel"])
    assert found.seeds == {"Burial": "burial"}


def test_seeds_need_a_name(songs_api, monkeypatch):
    def offline(mbids):
        raise httpx.ConnectError("ListenBrainz is down")

    monkeypatch.setattr(taste, "artist_names", offline)
    found = taste.from_songs(["Burial - Archangel"])
    assert found == taste.Taste({}, {"burial"})


TOP = [{"artist_mbid": f"mbid-{n}", "artist_name": f"Artist {n}", "listen_count": 100 - n} for n in range(7)]


def answer_user(monkeypatch, answer):
    def fake_top(username):
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(taste, "user_top_artists", fake_top)


def status_error(code):
    request = httpx.Request("GET", "https://api.listenbrainz.org/1/stats/user/rob/artists")
    return httpx.HTTPStatusError("error", request=request, response=httpx.Response(code, request=request))


def test_user_seeds_are_their_five_most_played(monkeypatch):
    answer_user(monkeypatch, TOP)
    found = taste.from_user("rob")
    assert list(found.seeds) == [f"Artist {n}" for n in range(5)]
    assert found.known == {f"mbid-{n}" for n in range(7)}


def test_artists_without_an_mbid_are_skipped(monkeypatch):
    answer_user(monkeypatch, [{"artist_mbid": None, "artist_name": "Unmapped", "listen_count": 900}, TOP[0]])
    assert taste.from_user("rob") == taste.Taste({"Artist 0": "mbid-0"}, {"mbid-0"})


def test_unknown_user_gives_none(monkeypatch):
    answer_user(monkeypatch, status_error(404))
    assert taste.from_user("nobody") is None


def test_user_without_stats_gives_nothing(monkeypatch):
    answer_user(monkeypatch, [])
    assert taste.from_user("new-user") == NOTHING


@pytest.mark.parametrize("error", [status_error(500), httpx.ConnectError("ListenBrainz is down")])
def test_failed_call_gives_nothing(monkeypatch, error):
    answer_user(monkeypatch, error)
    assert taste.from_user("rob") == NOTHING
