from app.ai.explain import explain, join_words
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


def test_join_words():
    assert join_words([]) == ""
    assert join_words(["ambient"]) == "ambient"
    assert join_words(["ambient", "drone"]) == "ambient and drone"
    assert join_words(["a", "b", "c"]) == "a, b and c"


def test_similar_artist_with_the_users_mood():
    evidence = Evidence(
        similar_to="Four Tet",
        match_rank=3,
        listeners=6270,
        genres=["ambient"],
        mood_match=True,
    )
    assert explain(track(evidence), mood="late night") == (
        "Similar to Four Tet, and fits “late night”"
    )


def test_numbers_are_left_to_the_page():
    # Rank, listeners and genres show in the page's own line (#103).
    evidence = Evidence(
        similar_to="Burial", match_rank=1, listeners=85_333, genres=["ambient"]
    )
    assert explain(track(evidence)) == "Similar to Burial"


def test_genre_only_pick():
    evidence = Evidence(genres=["shoegaze", "dream pop"], listeners=45)
    assert explain(track(evidence)) == "Tagged shoegaze and dream pop"


def test_mood_only_pick():
    evidence = Evidence(genres=["ambient"], mood_match=True, listeners=88)
    assert (
        explain(track(evidence), mood="studying")
        == "Tagged ambient, and fits “studying”"
    )


def test_mood_needs_both_a_match_and_the_users_words():
    matched = Evidence(similar_to="Burial", match_rank=2, mood_match=True)
    assert explain(track(matched), mood=None) == "Similar to Burial"
    unmatched = Evidence(similar_to="Burial", match_rank=2, mood_match=False)
    assert explain(track(unmatched), mood="rainy") == "Similar to Burial"


def test_no_evidence_keeps_the_engines_reason():
    assert explain(track(None, reason="Similar to Burial")) == "Similar to Burial"


def test_empty_evidence_keeps_the_engines_reason():
    assert explain(track(Evidence(), reason="Tagged shoegaze")) == "Tagged shoegaze"


def test_empty_evidence_with_a_mood_match_adds_the_mood():
    evidence = Evidence(mood_match=True)
    assert explain(track(evidence, reason="Tagged shoegaze"), mood="long drive") == (
        "Tagged shoegaze, and fits “long drive”"
    )
