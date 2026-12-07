from collections import Counter

import httpx
import pytest

from app.ai.schemas import ParsedRequest
from app.engine import playlist

SEEDS = {"Seed One": "seed-1", "Seed Two": "seed-2"}

SIMILAR = {
    "seed-1": [{"artist_mbid": "famous"}, {"artist_mbid": "rare"}, {"artist_mbid": "seed-2"}],
    "seed-2": [{"artist_mbid": "mid"}, {"artist_mbid": "rare"}],
}

POPULARITY = {"famous": 500_000, "rare": 2_000, "mid": 40_000}

TAGS = {
    "famous": {"pop": 10, "rock": 6},
    "rare": {"post-rock": 5, "ambient": 4},
    "mid": {"country": 8, "pop": 1},
}


def fake_resolve_artist(name):
    return SEEDS.get(name)


def fake_similar_artists(mbid):
    return SIMILAR[mbid]


def fake_artist_popularity(mbids):
    return {mbid: POPULARITY[mbid] for mbid in mbids if mbid in POPULARITY}


def fake_artist_top_recordings(mbid):
    return [
        {"recording_mbid": f"{mbid}-song-{n}", "recording_name": f"Song {n}", "artist_name": mbid}
        for n in range(1, 4)
    ]


def fake_artist_tags(mbids):
    return {mbid: TAGS.get(mbid, {}) for mbid in mbids}


@pytest.fixture
def fake_sources(monkeypatch):
    monkeypatch.setattr(playlist, "resolve_artist", fake_resolve_artist)
    monkeypatch.setattr(playlist, "similar_artists", fake_similar_artists)
    monkeypatch.setattr(playlist, "artist_popularity", fake_artist_popularity)
    monkeypatch.setattr(playlist, "artist_top_recordings", fake_artist_top_recordings)
    monkeypatch.setattr(playlist, "artist_tags", fake_artist_tags)


def build(names, niche=1.0, **request):
    return playlist.build_playlist(ParsedRequest(seed_artists=names, **request), niche=niche)


def artists(result):
    return {track.artist_mbid for track in result.tracks}


def test_at_most_two_tracks_per_artist(fake_sources):
    result = build(["Seed One", "Seed Two"])
    counts = Counter(track.artist_mbid for track in result.tracks)
    assert max(counts.values()) <= playlist.TRACKS_PER_ARTIST


def test_seed_artists_left_out(fake_sources):
    result = build(["Seed One", "Seed Two"])
    artists = {track.artist_mbid for track in result.tracks}
    assert "seed-1" not in artists
    assert "seed-2" not in artists


def test_least_popular_first(fake_sources):
    # niche starts at 1, so popularity decides the order
    result = build(["Seed One", "Seed Two"])
    order = [track.artist_mbid for track in result.tracks]
    assert order == ["rare", "rare", "mid", "mid", "famous", "famous"]


def test_niche_zero_puts_closest_matches_first(fake_sources):
    # famous is Seed One's closest match and mid is Seed Two's. They tie,
    # so they stay in seed order. rare is second on both lists.
    result = build(["Seed One", "Seed Two"], niche=0)
    order = [track.artist_mbid for track in result.tracks]
    assert order == ["famous", "famous", "mid", "mid", "rare", "rare"]


def test_reason_names_the_seed_that_found_it(fake_sources):
    result = build(["Seed One", "Seed Two"])
    reasons = {track.artist_mbid: track.reason for track in result.tracks}
    assert reasons["rare"] == "Similar to Seed One"
    assert reasons["mid"] == "Similar to Seed Two"


def test_stops_at_target(fake_sources, monkeypatch):
    monkeypatch.setattr(playlist, "TARGET_TRACKS", 3)
    result = build(["Seed One", "Seed Two"])
    assert len(result.tracks) == 3


def test_no_duplicate_songs(fake_sources, monkeypatch):
    def shared(mbid):
        return [{"recording_mbid": "collab", "recording_name": "Collab", "artist_name": "Both"}]
    monkeypatch.setattr(playlist, "artist_top_recordings", shared)
    result = build(["Seed One", "Seed Two"])
    assert len(result.tracks) == 1


def test_skips_a_seed_when_listenbrainz_fails(fake_sources, monkeypatch):
    def flaky(mbid):
        if mbid == "seed-1":
            raise httpx.HTTPError("503")
        return SIMILAR[mbid]
    monkeypatch.setattr(playlist, "similar_artists", flaky)
    result = build(["Seed One", "Seed Two"])
    assert {track.artist_mbid for track in result.tracks} == {"mid", "rare"}


def test_no_seeds_found_gives_empty_playlist(fake_sources):
    result = build(["Nobody"])
    assert result.tracks == []
    assert result.why_empty == "no_seeds"


def test_nothing_similar_says_why(fake_sources, monkeypatch):
    monkeypatch.setattr(playlist, "similar_artists", lambda mbid: [])
    result = build(["Seed One"])
    assert result.tracks == []
    assert result.why_empty == "no_similar"


def test_full_playlist_has_no_why_empty(fake_sources):
    assert build(["Seed One", "Seed Two"]).why_empty is None


def test_wanted_genre_keeps_only_matching_artists(fake_sources):
    # rock matches famous (rock) and rare (post-rock), not mid (country)
    result = build(["Seed One", "Seed Two"], tags=["rock"])
    assert artists(result) == {"famous", "rare"}


def test_excluded_genre_drops_artists(fake_sources):
    result = build(["Seed One", "Seed Two"], exclude_tags=["country"])
    assert artists(result) == {"famous", "rare"}


def test_a_stray_vote_does_not_exclude_an_artist(fake_sources):
    # mid has 1 pop vote against 8 for country, so "no pop" keeps it
    result = build(["Seed One", "Seed Two"], exclude_tags=["pop"])
    assert artists(result) == {"rare", "mid"}


def test_song_in_an_excluded_genre_is_skipped(fake_sources, monkeypatch):
    def tagged(mbid):
        return [
            {"recording_mbid": f"{mbid}-country", "recording_name": "Country", "tags": [{"tag": "country", "genre_mbid": "c"}]},
            {"recording_mbid": f"{mbid}-other", "recording_name": "Other"},
        ]
    monkeypatch.setattr(playlist, "artist_top_recordings", tagged)
    result = build(["Seed One", "Seed Two"], exclude_tags=["country"])
    assert {track.recording_mbid for track in result.tracks} == {"rare-other", "famous-other"}


def test_mood_genres_go_first_without_dropping_anyone(fake_sources):
    result = build(["Seed One", "Seed Two"], mood_tags=["country"])
    order = [track.artist_mbid for track in result.tracks]
    assert order == ["mid", "mid", "rare", "rare", "famous", "famous"]


def test_nothing_in_the_genre_says_why(fake_sources):
    result = build(["Seed One", "Seed Two"], tags=["black metal"])
    assert result.tracks == []
    assert result.why_empty == "no_genre_match"


def test_genres_are_asked_for_in_batches(fake_sources, monkeypatch):
    calls = []

    def counting(mbids):
        calls.append(len(mbids))
        return fake_artist_tags(mbids)
    monkeypatch.setattr(playlist, "artist_tags", counting)
    monkeypatch.setattr(playlist, "TAGS_PER_CALL", 2)
    build(["Seed One", "Seed Two"], tags=["rock"])
    assert calls == [2, 1]


def test_a_failed_genre_call_only_loses_its_artists(fake_sources, monkeypatch):
    def flaky(mbids):
        if "famous" in mbids:
            raise httpx.HTTPError("502")
        return fake_artist_tags(mbids)
    monkeypatch.setattr(playlist, "artist_tags", flaky)
    monkeypatch.setattr(playlist, "TAGS_PER_CALL", 1)
    result = build(["Seed One", "Seed Two"], tags=["rock"])
    assert artists(result) == {"rare"}


def test_no_genre_calls_without_genres_in_the_request(fake_sources, monkeypatch):
    calls = []

    def counting(mbids):
        calls.append(mbids)
        return {}
    monkeypatch.setattr(playlist, "artist_tags", counting)
    build(["Seed One", "Seed Two"])
    assert calls == []
