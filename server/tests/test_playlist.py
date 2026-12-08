from collections import Counter

import httpx
import pytest

from app.ai.schemas import ParsedRequest
from app.engine import playlist
from app.engine.taste import Taste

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


RADIO = [
    {"recording_mbid": "r-mid", "tag_count": 1},
    {"recording_mbid": "r-rare", "tag_count": 5},
    {"recording_mbid": "r-famous", "tag_count": 3},
    {"recording_mbid": "r-rare-2", "tag_count": 4},
]

SONG_ARTISTS = {"r-mid": "mid", "r-rare": "rare", "r-famous": "famous", "r-rare-2": "rare"}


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


def fake_tag_radio(tags):
    return RADIO


def fake_recording_artists(mbids):
    return {mbid: SONG_ARTISTS[mbid] for mbid in mbids if mbid in SONG_ARTISTS}


@pytest.fixture
def fake_sources(monkeypatch):
    monkeypatch.setattr(playlist, "resolve_artist", fake_resolve_artist)
    monkeypatch.setattr(playlist, "similar_artists", fake_similar_artists)
    monkeypatch.setattr(playlist, "artist_popularity", fake_artist_popularity)
    monkeypatch.setattr(playlist, "artist_top_recordings", fake_artist_top_recordings)
    monkeypatch.setattr(playlist, "artist_tags", fake_artist_tags)
    monkeypatch.setattr(playlist, "tag_radio", fake_tag_radio)
    monkeypatch.setattr(playlist, "recording_artists", fake_recording_artists)


def build(names, niche=1.0, username=None, new_to_me=0.0, songs=None, **request):
    return playlist.build_playlist(
        ParsedRequest(seed_artists=names, **request),
        niche=niche,
        username=username,
        new_to_me=new_to_me,
        songs=songs,
    )


def artists(result):
    return {track.artist_mbid for track in result.tracks}


def order(result):
    return [track.artist_mbid for track in result.tracks]


def evidence(result):
    return {track.artist_mbid: track.evidence for track in result.tracks}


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
    monkeypatch.setattr(playlist, "METADATA_PER_CALL", 2)
    build(["Seed One", "Seed Two"], tags=["rock"])
    assert calls == [2, 1]


def test_a_failed_genre_call_only_loses_its_artists(fake_sources, monkeypatch):
    def flaky(mbids):
        if "famous" in mbids:
            raise httpx.HTTPError("502")
        return fake_artist_tags(mbids)
    monkeypatch.setattr(playlist, "artist_tags", flaky)
    monkeypatch.setattr(playlist, "METADATA_PER_CALL", 1)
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


def test_genres_without_artists_find_artists_by_tag(fake_sources):
    # rock matches famous (rock) and rare (post-rock), not mid (country)
    result = build([], tags=["rock"])
    assert artists(result) == {"famous", "rare"}


def test_tag_artists_rank_by_their_most_tagged_song(fake_sources):
    candidates = playlist.find_tag_candidates(["rock"])
    assert sorted(candidates, key=lambda mbid: candidates[mbid]["rank"]) == ["rare", "famous", "mid"]


def test_niche_zero_follows_the_tag_votes(fake_sources):
    result = build([], niche=0, tags=["rock", "country"])
    order = [track.artist_mbid for track in result.tracks]
    assert order == ["rare", "rare", "famous", "famous", "mid", "mid"]


def test_reason_names_the_genres(fake_sources):
    result = build([], tags=["rock", "country"])
    assert {track.reason for track in result.tracks} == {"Tagged rock or country"}


def test_mood_genres_find_artists_when_no_genre_is_named(fake_sources, monkeypatch):
    asked = []

    def radio(tags):
        asked.append(tags)
        return RADIO
    monkeypatch.setattr(playlist, "tag_radio", radio)
    result = build([], mood_tags=["country"])
    assert asked == [["country"]]
    assert artists(result) == {"mid"}


def test_excluded_genre_still_applies_without_artists(fake_sources):
    # rare's ambient votes (4 of 5) make it a main genre
    result = build([], tags=["rock"], exclude_tags=["ambient"])
    assert artists(result) == {"famous"}


def test_artists_not_found_do_not_fall_back_to_genres(fake_sources, monkeypatch):
    asked = []
    monkeypatch.setattr(playlist, "tag_radio", lambda tags: asked.append(tags) or RADIO)
    result = build(["Nobody"], tags=["rock"])
    assert result.why_empty == "no_seeds"
    assert asked == []


def test_no_artists_or_genres_says_no_seeds(fake_sources):
    assert build([]).why_empty == "no_seeds"


def test_failed_tag_search_says_no_genre_match(fake_sources, monkeypatch):
    def broken(tags):
        raise httpx.HTTPError("502")
    monkeypatch.setattr(playlist, "tag_radio", broken)
    result = build([], tags=["rock"])
    assert result.tracks == []
    assert result.why_empty == "no_genre_match"


def test_failed_artist_lookup_only_loses_its_songs(fake_sources, monkeypatch):
    def flaky(mbids):
        if "r-famous" in mbids:
            raise httpx.HTTPError("502")
        return fake_recording_artists(mbids)
    monkeypatch.setattr(playlist, "recording_artists", flaky)
    monkeypatch.setattr(playlist, "METADATA_PER_CALL", 1)
    assert set(playlist.find_tag_candidates(["rock"])) == {"rare", "mid"}


def test_tag_ranks_stay_in_a_seeds_range(fake_sources, monkeypatch):
    songs = [{"recording_mbid": f"song-{n}", "tag_count": 1} for n in range(80)]
    monkeypatch.setattr(playlist, "tag_radio", lambda tags: songs)
    monkeypatch.setattr(playlist, "recording_artists", lambda mbids: {mbid: f"by-{mbid}" for mbid in mbids})
    candidates = playlist.find_tag_candidates(["rock"])
    assert len(candidates) == 80
    assert max(info["rank"] for info in candidates.values()) < playlist.SIMILAR_PER_SEED


def test_evidence_names_the_seed_and_how_close_a_match(fake_sources):
    # rare is second on both lists, and on a tie Seed One keeps it
    found = evidence(build(["Seed One", "Seed Two"]))
    assert (found["rare"].similar_to, found["rare"].match_rank) == ("Seed One", 2)
    assert (found["mid"].similar_to, found["mid"].match_rank) == ("Seed Two", 1)


def test_evidence_has_the_listener_count(fake_sources):
    assert evidence(build(["Seed One", "Seed Two"]))["rare"].listeners == 2_000


def test_evidence_lists_the_requested_genres_each_song_matched(fake_sources):
    found = evidence(build(["Seed One", "Seed Two"], tags=["rock", "ambient"]))
    assert found["rare"].genres == ["rock", "ambient"]
    assert found["famous"].genres == ["rock"]


def test_evidence_uses_a_songs_own_genres(fake_sources, monkeypatch):
    # famous is pop and rock, but this song is only tagged post-rock
    def tagged(mbid):
        return [{"recording_mbid": f"{mbid}-song", "recording_name": "Song", "tags": [{"tag": "post-rock", "genre_mbid": "p"}]}]
    monkeypatch.setattr(playlist, "artist_top_recordings", tagged)
    found = evidence(build(["Seed One", "Seed Two"], tags=["rock", "pop"]))
    assert found["famous"].genres == ["rock"]


def test_evidence_marks_artists_that_fit_the_mood(fake_sources):
    found = evidence(build(["Seed One", "Seed Two"], mood_tags=["country"]))
    assert found["mid"].mood_match
    assert not found["rare"].mood_match


def test_genre_only_picks_have_no_seed_or_rank(fake_sources):
    found = evidence(build([], tags=["rock"]))
    assert found["rare"].similar_to is None
    assert found["rare"].match_rank is None
    assert found["rare"].genres == ["rock"]


def test_made_from_lists_the_seeds_that_were_found(fake_sources):
    assert build(["Seed One", "Nobody", "Seed Two"]).made_from == ["Seed One", "Seed Two"]


def test_made_from_lists_the_genres_without_artists(fake_sources):
    assert build([], tags=["rock", "country"]).made_from == ["rock", "country"]


def test_made_from_lists_the_mood_genres_when_they_found_the_artists(fake_sources):
    assert build([], mood_tags=["country"]).made_from == ["country"]


def test_songs_the_artist_is_only_featured_on_are_skipped(fake_sources, monkeypatch):
    def with_a_feature(mbid):
        return [
            {"recording_mbid": f"{mbid}-feature", "recording_name": "Feature", "artist_mbids": ["someone-famous", mbid]},
            {"recording_mbid": f"{mbid}-own", "recording_name": "Own", "artist_mbids": [mbid]},
        ]
    monkeypatch.setattr(playlist, "artist_top_recordings", with_a_feature)
    result = build(["Seed One", "Seed Two"])
    assert {track.recording_mbid for track in result.tracks} == {"famous-own", "rare-own", "mid-own"}


def test_songs_featuring_a_seed_are_skipped(fake_sources, monkeypatch):
    def featuring_the_seed(mbid):
        return [
            {"recording_mbid": f"{mbid}-with-seed", "recording_name": "With Seed", "artist_mbids": [mbid, "seed-1"]},
            {"recording_mbid": f"{mbid}-own", "recording_name": "Own", "artist_mbids": [mbid]},
        ]
    monkeypatch.setattr(playlist, "artist_top_recordings", featuring_the_seed)
    result = build(["Seed One", "Seed Two"])
    assert {track.recording_mbid for track in result.tracks} == {"famous-own", "rare-own", "mid-own"}


def test_songs_without_credits_are_kept():
    assert playlist.leads({"recording_mbid": "r1"}, "rare")


class FakeListener:
    def __init__(self):
        self.songs = Taste({}, set())
        self.user = Taste({}, set())  # None means no such user
        self.users_asked = []

    def from_songs(self, lines):
        return self.songs if lines else Taste({}, set())

    def from_user(self, username):
        self.users_asked.append(username)
        return self.user


@pytest.fixture
def listener(monkeypatch):
    fake = FakeListener()
    monkeypatch.setattr(playlist, "from_songs", fake.from_songs)
    monkeypatch.setattr(playlist, "from_user", fake.from_user)
    return fake


def test_pasted_songs_supply_the_seeds(fake_sources, listener):
    listener.songs = Taste({"Seed One": "seed-1"}, {"seed-1"})
    result = build([], songs=["Seed One - Song"])
    assert result.made_from == ["Seed One"]
    assert {track.reason for track in result.tracks} == {"Similar to Seed One"}


def test_typed_artists_come_before_pasted_songs(fake_sources, listener):
    listener.songs = Taste({"Seed One": "seed-1"}, {"seed-1"})
    assert build(["Seed Two"], songs=["Seed One - Song"]).made_from == ["Seed Two"]


def test_username_supplies_the_seeds_on_its_own(fake_sources, listener):
    listener.user = Taste({"Seed Two": "seed-2"}, {"seed-2"})
    assert build([], username="rob").made_from == ["Seed Two"]


def test_pasted_songs_come_before_the_username(fake_sources, listener):
    listener.songs = Taste({"Seed One": "seed-1"}, {"seed-1"})
    listener.user = Taste({"Seed Two": "seed-2"}, {"seed-2"})
    assert build([], username="rob", songs=["Seed One - Song"]).made_from == ["Seed One"]
    assert listener.users_asked == []


def test_pasted_songs_that_match_nothing_fall_back_to_the_username(fake_sources, listener):
    listener.user = Taste({"Seed Two": "seed-2"}, {"seed-2"})
    assert build([], username="rob", songs=["Nobody - Nothing"]).made_from == ["Seed Two"]


def test_username_is_looked_up_for_new_to_me(fake_sources, listener):
    build(["Seed One"], username="rob", new_to_me=0.5)
    assert listener.users_asked == ["rob"]


def test_unknown_user_says_no_user(fake_sources, listener):
    listener.user = None
    result = build([], username="nobody")
    assert result.tracks == []
    assert result.why_empty == "no_user"


def test_user_without_stats_says_no_user_stats(fake_sources, listener):
    assert build([], username="new-user").why_empty == "no_user_stats"


def test_genres_are_used_when_the_username_gives_nothing(fake_sources, listener):
    listener.user = None
    result = build([], username="nobody", tags=["rock"])
    assert result.made_from == ["rock"]
    assert result.notes == ["no_user"]
    assert artists(result) == {"famous", "rare"}


def test_new_to_me_one_leaves_out_every_known_artist(fake_sources, listener):
    listener.songs = Taste({}, {"mid"})
    listener.user = Taste({}, {"rare"})
    result = build(["Seed One", "Seed Two"], username="rob", new_to_me=1, songs=["Mid - Song"])
    assert artists(result) == {"famous"}


@pytest.mark.parametrize(("new_to_me", "expected"), [
    (0.5, ["rare", "rare", "famous", "famous"]),
    (0.75, ["rare", "famous", "famous"]),
])
def test_new_to_me_caps_the_share_of_known_artist_songs(fake_sources, listener, monkeypatch, new_to_me, expected):
    # Least popular first is rare, mid, famous. With 4 songs, 0.5 leaves room
    # for 2 by known artists and 0.75 for 1, so mid never gets a turn
    monkeypatch.setattr(playlist, "TARGET_TRACKS", 4)
    listener.user = Taste({}, {"rare", "mid"})
    result = build(["Seed One", "Seed Two"], username="rob", new_to_me=new_to_me)
    assert order(result) == expected


def test_known_artists_past_the_cap_are_not_looked_up(fake_sources, listener, monkeypatch):
    asked = []

    def counting(mbid):
        asked.append(mbid)
        return fake_artist_top_recordings(mbid)
    monkeypatch.setattr(playlist, "artist_top_recordings", counting)
    listener.user = Taste({}, {"rare"})
    build(["Seed One", "Seed Two"], username="rob", new_to_me=1)
    assert asked == ["mid", "famous"]


def test_new_to_me_zero_leaves_known_artists_in_place(fake_sources, listener):
    listener.songs = Taste({}, {"rare"})
    result = build(["Seed One", "Seed Two"], songs=["Rare - Song"])
    assert order(result) == ["rare", "rare", "mid", "mid", "famous", "famous"]


def test_new_to_me_one_skips_songs_featuring_a_known_artist(fake_sources, listener, monkeypatch):
    listener.user = Taste({}, {"pharrell"})

    def featuring(mbid):
        return [
            {"recording_mbid": f"{mbid}-with-pharrell", "recording_name": "With Pharrell", "artist_mbids": [mbid, "pharrell"]},
            {"recording_mbid": f"{mbid}-own", "recording_name": "Own", "artist_mbids": [mbid]},
        ]
    monkeypatch.setattr(playlist, "artist_top_recordings", featuring)
    result = build(["Seed One", "Seed Two"], username="rob", new_to_me=1)
    assert {track.recording_mbid for track in result.tracks} == {"famous-own", "rare-own", "mid-own"}


def resolve_or_fail(name):
    if name == "Flaky":
        raise httpx.HTTPStatusError("503", request=httpx.Request("GET", "https://musicbrainz.org"), response=httpx.Response(503))
    return fake_resolve_artist(name)


def test_failed_artist_lookups_say_lookup_failed(fake_sources, monkeypatch):
    monkeypatch.setattr(playlist, "resolve_artist", resolve_or_fail)
    result = build(["Flaky", "Nobody"])
    assert result.tracks == []
    assert result.why_empty == "lookup_failed"


def test_a_failed_lookup_next_to_found_artists_is_noted(fake_sources, monkeypatch):
    monkeypatch.setattr(playlist, "resolve_artist", resolve_or_fail)
    result = build(["Seed One", "Flaky"])
    assert result.made_from == ["Seed One"]
    assert result.notes == ["lookup_failed"]


def test_unknown_user_next_to_typed_artists_is_noted(fake_sources, listener):
    listener.user = None
    result = build(["Seed One", "Seed Two"], username="nobody", new_to_me=0.5)
    assert len(result.tracks) > 0
    assert result.notes == ["no_user"]


def test_user_without_stats_next_to_typed_artists_is_noted(fake_sources, listener):
    result = build(["Seed One", "Seed Two"], username="new-user", new_to_me=0.5)
    assert result.notes == ["no_user_stats"]


def test_a_username_that_was_not_needed_gives_no_note(fake_sources, listener):
    listener.user = None
    assert build(["Seed One", "Seed Two"], username="nobody").notes == []


def test_no_notes_when_nothing_went_wrong(fake_sources):
    assert build(["Seed One", "Seed Two"]).notes == []
