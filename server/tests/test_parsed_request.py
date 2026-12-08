import pytest

from app.ai.schemas import ParsedRequest, known_genre


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("post-rock", "post-rock"),
        ("Shoegaze", "shoegaze"),
        # Spelling differences become MusicBrainz's name.
        ("lofi", "lo-fi"),
        ("hip-hop", "hip hop"),
        ("drum n bass", None),
        ("  dream   pop ", "dream pop"),
        # A trailing "music" is dropped, unless it's part of the genre.
        ("electronic music", "electronic"),
        ("christmas music", "christmas music"),
        # Words several genres are built from work with the engine's matching.
        ("indie", "indie"),
        # A word only one or two genres use isn't a family of genres.
        ("love", None),
        ("chamber", None),
        # Not genres.
        ("sad girl", None),
        ("music", None),
        ("", None),
    ],
)
def test_known_genre(name, expected):
    assert known_genre(name) == expected


def test_genres_get_musicbrainz_names():
    parsed = ParsedRequest(tags=["lofi", "Hip-Hop"], exclude_tags=["country music"])
    assert parsed.tags == ["lo-fi", "hip hop"]
    assert parsed.exclude_tags == ["country"]
    assert parsed.unsupported == []


def test_unknown_genre_the_user_asked_for_goes_in_unsupported():
    parsed = ParsedRequest(tags=["shoegaze", "sad girl"], exclude_tags=["yacht vibes"])
    assert parsed.tags == ["shoegaze"]
    assert parsed.exclude_tags == []
    assert parsed.unsupported == ['"sad girl" as a genre', '"yacht vibes" as a genre']


def test_unknown_mood_genres_are_dropped_quietly():
    parsed = ParsedRequest(mood="rainy", mood_tags=["dream pop", "rainy core"])
    assert parsed.mood_tags == ["dream pop"]
    assert parsed.unsupported == []


def test_mood_genres_skip_genres_already_asked_for():
    parsed = ParsedRequest(tags=["ambient"], mood_tags=["Ambient", "drone"])
    assert parsed.mood_tags == ["drone"]


def test_repeats_are_removed():
    parsed = ParsedRequest(tags=["lo-fi", "lofi", "Lo Fi"])
    assert parsed.tags == ["lo-fi"]


def test_unsupported_stays_at_five():
    parsed = ParsedRequest(
        tags=["aa", "bb", "cc"],
        exclude_tags=["dd", "ee"],
        unsupported=["20 songs", "instrumental only"],
    )
    assert len(parsed.unsupported) == 5
    assert parsed.unsupported[:2] == ["20 songs", "instrumental only"]


def test_gemini_schema_fields():
    # Gemini gets this schema; the validator must not change what it asks for.
    properties = ParsedRequest.model_json_schema()["properties"]
    assert set(properties) == {
        "tags",
        "exclude_tags",
        "mood",
        "mood_tags",
        "year_min",
        "year_max",
        "popularity",
        "seed_artists",
        "unsupported",
    }
    assert ParsedRequest().popularity is None


def test_blank_genres_are_skipped_quietly():
    parsed = ParsedRequest(tags=["  ", "shoegaze"], exclude_tags=[""])
    assert parsed.tags == ["shoegaze"]
    assert parsed.unsupported == []


def test_spellings_that_squash_the_same_pick_the_first_alphabetically():
    # Both are on MusicBrainz's list and squash to "hypertechno".
    assert known_genre("hypertechno") == "hyper techno"
    assert known_genre("Hyper-Techno") == "hyper techno"
