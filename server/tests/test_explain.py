import pytest

from app.ai.explain import explain, join_words, ordinal
from app.engine.schemas import Evidence, Track


def track(evidence: Evidence | None, reason: str = "Similar to Burial") -> Track:
    return Track(
        recording_mbid="e66b1022-d2d4-4d92-8916-72970de6426e",
        recording_name="Archangel",
        artist_mbid="9ddce51c-2b75-4b3e-ac8c-1db09e7c89c6",
        artist_name="Burial",
        reason=reason,
        evidence=evidence,
    )


@pytest.mark.parametrize(
    ("n", "expected"),
    [
        (1, "1st"),
        (2, "2nd"),
        (3, "3rd"),
        (4, "4th"),
        (11, "11th"),
        (12, "12th"),
        (13, "13th"),
        (21, "21st"),
        (22, "22nd"),
        (50, "50th"),
        (101, "101st"),
        (111, "111th"),
    ],
)
def test_ordinal(n, expected):
    assert ordinal(n) == expected


def test_join_words():
    assert join_words([]) == ""
    assert join_words(["ambient"]) == "ambient"
    assert join_words(["ambient", "drone"]) == "ambient and drone"
    assert join_words(["a", "b", "c"]) == "a, b and c"


def test_everything_the_engine_knows():
    evidence = Evidence(
        similar_to="Four Tet",
        match_rank=3,
        listeners=6270,
        genres=["ambient"],
        mood_match=True,
    )
    assert explain(track(evidence), mood="late night") == (
        "Similar to Four Tet (its 3rd closest match) · matches ambient"
        " · fits “late night” · 6,270 listeners"
    )


def test_closest_match():
    evidence = Evidence(similar_to="Burial", match_rank=1, listeners=85_333)
    assert explain(track(evidence)) == (
        "Similar to Burial (its closest match) · 85,333 listeners"
    )


def test_genre_only_pick():
    evidence = Evidence(genres=["shoegaze", "dream pop"], listeners=45)
    assert explain(track(evidence)) == "Tagged shoegaze and dream pop · 45 listeners"


def test_one_listener():
    evidence = Evidence(similar_to="Burial", match_rank=7, listeners=1)
    assert explain(track(evidence)).endswith("· 1 listener")


def test_no_listener_count_is_left_out():
    evidence = Evidence(similar_to="Burial", match_rank=7)
    assert explain(track(evidence)) == "Similar to Burial (its 7th closest match)"


def test_mood_needs_both_a_match_and_the_users_words():
    matched = Evidence(similar_to="Burial", match_rank=2, mood_match=True)
    assert "fits" not in explain(track(matched), mood=None)
    unmatched = Evidence(similar_to="Burial", match_rank=2, mood_match=False)
    assert "fits" not in explain(track(unmatched), mood="rainy")


def test_mood_only_pick():
    evidence = Evidence(genres=["ambient"], mood_match=True, listeners=88)
    assert explain(track(evidence), mood="studying") == (
        "Tagged ambient · fits “studying” · 88 listeners"
    )


def test_no_evidence_keeps_the_engines_reason():
    assert explain(track(None, reason="Similar to Burial")) == "Similar to Burial"


def test_empty_evidence_keeps_the_engines_reason():
    assert explain(track(Evidence(), reason="Tagged shoegaze")) == "Tagged shoegaze"
