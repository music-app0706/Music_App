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


@pytest.fixture
def fake_sources(monkeypatch):
    monkeypatch.setattr(playlist, "resolve_artist", fake_resolve_artist)
    monkeypatch.setattr(playlist, "similar_artists", fake_similar_artists)
    monkeypatch.setattr(playlist, "artist_popularity", fake_artist_popularity)
    monkeypatch.setattr(playlist, "artist_top_recordings", fake_artist_top_recordings)


def build(names, **options):
    return playlist.build_playlist(ParsedRequest(seed_artists=names), **options)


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