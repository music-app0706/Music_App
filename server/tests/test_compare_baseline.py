from app.engine.schemas import Track
from scripts import compare_baseline as cb

CANDIDATES = {
    "famous": {"seed": "Seed", "rank": 0},
    "mid": {"seed": "Seed", "rank": 1},
    "unknown": {"seed": "Seed", "rank": 2},
    "rare": {"seed": "Seed", "rank": 4},
}
LISTENERS = {"famous": 500_000, "mid": 40_000, "rare": 2_000}


def track(artist):
    return Track(
        recording_mbid=f"{artist}-song",
        recording_name="Song",
        artist_mbid=artist,
        artist_name=artist,
        reason="Similar to Seed",
    )


def result(engine_tracks, engine_median, baseline_median, engine_rank=5, baseline_rank=20):
    return {
        "engine": {"tracks": engine_tracks, "median_listeners": engine_median, "match_rank": engine_rank},
        "baseline": {"tracks": 25, "median_listeners": baseline_median, "match_rank": baseline_rank},
    }


def test_baseline_puts_most_popular_first():
    assert cb.popular_order(CANDIDATES, LISTENERS) == ["famous", "mid", "rare", "unknown"]


def test_summary_of_a_playlist():
    tracks = [track("famous"), track("mid"), track("mid"), track("rare")]
    summary = cb.summarize(tracks, LISTENERS, CANDIDATES)
    assert summary == {"tracks": 4, "median_listeners": 40_000, "under_cutoff": 0.75, "match_rank": 1}


def test_artists_without_a_listener_count_are_left_out_of_the_numbers():
    summary = cb.summarize([track("rare"), track("unknown")], LISTENERS, CANDIDATES)
    assert summary["tracks"] == 2
    assert summary["median_listeners"] == 2_000
    assert summary["under_cutoff"] == 1.0


def test_empty_playlist():
    summary = cb.summarize([], LISTENERS, CANDIDATES)
    assert summary == {"tracks": 0, "median_listeners": None, "under_cutoff": 0.0, "match_rank": None}


def test_passes_when_12_of_15_profiles_meet_every_check():
    results = [result(25, 30_000, 400_000)] * 12 + [result(10, 500_000, 400_000, engine_rank=25)] * 3
    assert cb.verdict(results) == {"full": 12, "more_niche": 12, "as_close": 12, "needed": 12, "passes": True}


def test_fails_when_too_few_profiles_are_full():
    results = [result(25, 30_000, 400_000)] * 11 + [result(10, 30_000, 400_000)] * 4
    summary = cb.verdict(results)
    assert summary["full"] == 11
    assert summary["passes"] is False


def test_a_profile_with_no_listener_counts_is_not_more_niche():
    assert cb.verdict([result(25, None, 400_000)])["more_niche"] == 0


def test_fails_when_matches_are_further_than_baseline():
    results = [result(25, 30_000, 400_000)] * 11 + [result(25, 30_000, 400_000, engine_rank=25)] * 4
    summary = cb.verdict(results)
    assert summary["as_close"] == 11
    assert summary["passes"] is False


def test_equal_match_rank_counts_as_close():
    assert cb.verdict([result(25, 30_000, 400_000, engine_rank=7, baseline_rank=7)])["as_close"] == 1
