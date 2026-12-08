import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.ai.schemas import ParsedRequest
from app.api import playlist as playlist_api
from app.api.rate_limit import playlist_limiter
from app.config import settings
from app.db import SessionLocal
from app.engine.schemas import Evidence, Playlist, Track
from app.main import app
from app.models import SavedPlaylist

client = TestClient(app)

TRACK = Track(
    recording_mbid="e66b1022-d2d4-4d92-8916-72970de6426e",
    recording_name="Archangel",
    artist_mbid="9ddce51c-2b75-4b3e-ac8c-1db09e7c89c6",
    artist_name="Burial",
    release_name="Untrue",
    reason="Similar to Four Tet",
)


@pytest.fixture(autouse=True)
def has_keys(monkeypatch):
    # CI has no real keys, and the endpoint refuses to run without them.
    monkeypatch.setattr(settings, "listenbrainz_token", "test-token")
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")


@pytest.fixture(autouse=True)
def fresh_rate_limit():
    # Every test starts with no builds counted against the test client.
    playlist_limiter.reset()


class FakeParser:
    """Stands in for Gemini: remembers the text and returns `result`."""

    def __init__(self):
        self.result: ParsedRequest | None = ParsedRequest()
        self.texts: list[str] = []
        self.artists: list[list[str] | None] = []
        self.changes: list[list[str] | None] = []

    def __call__(
        self,
        text: str,
        artists: list[str] | None = None,
        changes: list[str] | None = None,
    ):
        self.texts.append(text)
        self.artists.append(artists)
        self.changes.append(changes)
        return self.result


@pytest.fixture(autouse=True)
def parser(monkeypatch):
    fake = FakeParser()
    monkeypatch.setattr(playlist_api, "parse_request", fake)
    return fake


def fake_engine(monkeypatch, tracks, why_empty=None, made_from=None):
    """Replace the engine where the endpoint uses it, and remember its input."""
    calls = []

    def fake_build_playlist(
        parsed: ParsedRequest,
        niche: float,
        username: str | None = None,
        new_to_me: float = 0.0,
        songs: list[str] | None = None,
    ) -> Playlist:
        calls.append(
            {
                "parsed": parsed,
                "niche": niche,
                "username": username,
                "new_to_me": new_to_me,
                "songs": songs,
            }
        )
        return Playlist(tracks=tracks, why_empty=why_empty, made_from=made_from or [])

    monkeypatch.setattr(playlist_api, "build_playlist", fake_build_playlist)
    return calls


# Ids of playlists the tests saved, so only those get deleted. Tests share
# the dev database, so deleting anything else could remove real playlists.
created_ids: list[str] = []


def post_playlist(body: dict):
    response = client.post("/playlist", json=body)
    if response.status_code == 200:
        created_ids.append(response.json()["id"])
    return response


@pytest.fixture(autouse=True)
def delete_created_playlists():
    """Delete playlists a test saved, even when the test fails."""
    yield
    with SessionLocal() as db:
        db.execute(delete(SavedPlaylist).where(SavedPlaylist.id.in_(created_ids)))
        db.commit()
    created_ids.clear()


def get_saved(playlist_id: str) -> SavedPlaylist | None:
    with SessionLocal() as db:
        return db.get(SavedPlaylist, playlist_id)


def test_creates_and_saves_playlist(monkeypatch, parser):
    calls = fake_engine(monkeypatch, [TRACK])

    response = post_playlist({"artists": [" Four Tet ", "Burial"], "niche": 0.3})

    assert response.status_code == 200
    body = response.json()
    assert body["id"]
    assert body["tracks"] == [TRACK.model_dump()]
    assert body["unsupported"] == []
    assert body["parse_failed"] is False
    # Names are trimmed and passed to the engine as seed artists, with the slider.
    assert calls[0]["parsed"].seed_artists == ["Four Tet", "Burial"]
    assert calls[0]["niche"] == 0.3
    # No request text, so Gemini isn't called.
    assert parser.texts == []

    saved = get_saved(body["id"])
    assert saved is not None
    assert saved.tracks == [TRACK.model_dump()]
    assert saved.request == {
        "artists": ["Four Tet", "Burial"],
        "request": "",
        "niche": 0.3,
        "listenbrainz_username": "",
        "new_to_me": 0.0,
        "songs": "",
    }


def test_niche_defaults_to_the_middle(monkeypatch):
    calls = fake_engine(monkeypatch, [TRACK])

    response = post_playlist({"artists": ["Burial"]})

    assert response.status_code == 200
    assert calls[0]["niche"] == 0.5


def test_request_text_is_parsed_and_artists_merged(monkeypatch, parser):
    calls = fake_engine(monkeypatch, [TRACK])
    parser.result = ParsedRequest(
        seed_artists=["burial", "Four Tet"],
        mood="rainy night",
        unsupported=["instrumental only"],
    )

    response = post_playlist(
        {
            "artists": ["Burial"],
            "request": " like Four Tet, for a rainy night, instrumental only ",
        },
    )

    assert response.status_code == 200
    assert parser.texts == ["like Four Tet, for a rainy night, instrumental only"]
    parsed = calls[0]["parsed"]
    # Typed artists come first; "burial" from the text is the same artist.
    assert parsed.seed_artists == ["Burial", "Four Tet"]
    assert parsed.mood == "rainy night"
    assert response.json()["unsupported"] == ["instrumental only"]

    saved = get_saved(response.json()["id"])
    assert saved.parsed_request["mood"] == "rainy night"
    assert saved.parsed_request["seed_artists"] == ["Burial", "Four Tet"]


def test_merged_artists_stop_at_five(monkeypatch, parser):
    calls = fake_engine(monkeypatch, [TRACK])
    parser.result = ParsedRequest(seed_artists=["F", "G"])

    response = post_playlist(
        {"artists": ["A", "B", "C", "D", "E"], "request": "like F and G"},
    )

    assert response.status_code == 200
    assert calls[0]["parsed"].seed_artists == ["A", "B", "C", "D", "E"]
    # The user is told which artists didn't fit.
    assert response.json()["unsupported"] == ["more than 5 artists (left out F, G)"]


def test_left_out_artists_come_after_geminis_notes(monkeypatch, parser):
    fake_engine(monkeypatch, [TRACK])
    parser.result = ParsedRequest(seed_artists=["F"], unsupported=["20 songs"])

    response = post_playlist(
        {"artists": ["A", "B", "C", "D", "E"], "request": "like F, 20 songs"},
    )

    assert response.json()["unsupported"] == [
        "20 songs",
        "more than 5 artists (left out F)",
    ]


def test_nothing_left_out_means_no_note(monkeypatch, parser):
    fake_engine(monkeypatch, [TRACK])
    parser.result = ParsedRequest(seed_artists=["Burial"])

    response = post_playlist(
        {"artists": ["A", "B", "C", "D", "burial"], "request": "x"}
    )

    assert response.json()["unsupported"] == []


def test_mood_only_request(monkeypatch, parser):
    calls = fake_engine(monkeypatch, [TRACK])
    parser.result = ParsedRequest(mood="studying", mood_tags=["ambient"])

    response = post_playlist({"request": "music for studying"})

    assert response.status_code == 200
    assert calls[0]["parsed"].seed_artists == []
    assert calls[0]["parsed"].mood_tags == ["ambient"]


def test_mood_only_with_no_tracks_suggests_an_artist(monkeypatch, parser):
    fake_engine(monkeypatch, [])
    parser.result = ParsedRequest(mood="studying")

    response = post_playlist({"request": "music for studying"})

    assert response.status_code == 422
    assert "Try naming an artist" in response.json()["detail"]


def test_parse_failure_falls_back_to_typed_artists(monkeypatch, parser):
    calls = fake_engine(monkeypatch, [TRACK])
    parser.result = None

    response = post_playlist({"artists": ["Burial"], "request": "rainy night"})

    assert response.status_code == 200
    assert response.json()["parse_failed"] is True
    assert calls[0]["parsed"].seed_artists == ["Burial"]


def test_parse_failure_without_artists_returns_503(monkeypatch, parser):
    calls = fake_engine(monkeypatch, [TRACK])
    parser.result = None

    response = post_playlist({"request": "rainy night"})

    assert response.status_code == 503
    assert "name an artist" in response.json()["detail"]
    assert calls == []


def test_no_tracks_returns_422_and_saves_nothing(monkeypatch):
    fake_engine(monkeypatch, [], why_empty="no_seeds")
    with SessionLocal() as db:
        before = db.query(SavedPlaylist).count()

    response = post_playlist({"artists": ["Not A Real Band"]})

    assert response.status_code == 422
    assert "couldn't find" in response.json()["detail"]
    with SessionLocal() as db:
        assert db.query(SavedPlaylist).count() == before


@pytest.mark.parametrize(
    ("why_empty", "words"),
    [
        ("no_seeds", "Check the spelling"),
        ("no_similar", "couldn't find music similar"),
        ("no_genre_match", "fits the genres you asked for"),
        (None, "Try different artists"),
    ],
)
def test_empty_playlist_message_says_why(monkeypatch, why_empty, words):
    fake_engine(monkeypatch, [], why_empty=why_empty)

    response = post_playlist({"artists": ["Burial"]})

    assert response.status_code == 422
    assert words in response.json()["detail"]


def test_no_artists_and_no_genres_suggests_an_artist(monkeypatch, parser):
    fake_engine(monkeypatch, [], why_empty="no_seeds")
    parser.result = ParsedRequest(mood="studying")

    response = post_playlist({"request": "something for studying"})

    assert response.status_code == 422
    assert "Try naming an artist" in response.json()["detail"]


def test_genres_only_with_no_match_says_so(monkeypatch, parser):
    fake_engine(monkeypatch, [], why_empty="no_genre_match")
    parser.result = ParsedRequest(tags=["ambient"])

    response = post_playlist({"request": "ambient"})

    assert response.status_code == 422
    assert "couldn't find songs in those genres" in response.json()["detail"]


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"artists": []},
        {"artists": [], "request": "   "},
        {"artists": ["   "]},
        {"artists": ["a", "b", "c", "d", "e", "f"]},
        {"artists": ["Burial"], "niche": 2},
        {"request": "x" * 301},
        {"songs": "\n  \n"},
        {"listenbrainz_username": "   "},
        {"listenbrainz_username": "x" * 65},
        {"artists": ["Burial"], "new_to_me": 1.5},
        {"songs": "\n".join(f"Artist - Song {n}" for n in range(51))},
        {"songs": "Artist - " + "x" * 200},
    ],
)
def test_rejects_bad_input(monkeypatch, parser, body):
    calls = fake_engine(monkeypatch, [TRACK])

    response = post_playlist(body)

    assert response.status_code == 422
    assert calls == []
    assert parser.texts == []


def test_missing_token_fails_loudly(monkeypatch):
    calls = fake_engine(monkeypatch, [TRACK])
    monkeypatch.setattr(settings, "listenbrainz_token", "")

    response = post_playlist({"artists": ["Burial"]})

    assert response.status_code == 503
    assert calls == []


def test_missing_gemini_key_fails_loudly_for_request_text(monkeypatch, parser):
    calls = fake_engine(monkeypatch, [TRACK])
    monkeypatch.setattr(settings, "gemini_api_key", "")

    response = post_playlist({"request": "rainy night"})

    assert response.status_code == 503
    assert calls == []
    assert parser.texts == []


def test_artists_only_works_without_gemini_key(monkeypatch):
    fake_engine(monkeypatch, [TRACK])
    monkeypatch.setattr(settings, "gemini_api_key", "")

    response = post_playlist({"artists": ["Burial"]})

    assert response.status_code == 200


def test_too_many_playlists_returns_429(monkeypatch):
    calls = fake_engine(monkeypatch, [TRACK])
    monkeypatch.setattr(settings, "playlists_per_hour", 2)

    responses = [post_playlist({"artists": ["Burial"]}) for _ in range(3)]

    assert [r.status_code for r in responses] == [200, 200, 429]
    assert "Try again in 60 minutes" in responses[2].json()["detail"]
    assert responses[2].headers["Retry-After"] == "3600"
    assert len(calls) == 2


def test_bad_input_does_not_use_up_the_limit(monkeypatch):
    fake_engine(monkeypatch, [TRACK])
    monkeypatch.setattr(settings, "playlists_per_hour", 1)

    assert post_playlist({}).status_code == 422
    assert post_playlist({"artists": ["Burial"]}).status_code == 200


def test_another_ip_has_its_own_limit(monkeypatch):
    fake_engine(monkeypatch, [TRACK])
    monkeypatch.setattr(settings, "playlists_per_hour", 1)
    other = TestClient(app, client=("203.0.113.7", 50000))

    assert post_playlist({"artists": ["Burial"]}).status_code == 200
    response = other.post("/playlist", json={"artists": ["Burial"]})

    assert response.status_code == 200
    created_ids.append(response.json()["id"])


def test_taste_inputs_are_saved(monkeypatch):
    fake_engine(monkeypatch, [TRACK])

    response = post_playlist(
        {
            "artists": ["Burial"],
            "listenbrainz_username": " rob ",
            "new_to_me": 0.8,
            "songs": "Burial - Archangel\n\n  Four Tet - Two Thousand and Seventeen  \n",
        }
    )

    assert response.status_code == 200
    saved = get_saved(response.json()["id"])
    assert saved.request["listenbrainz_username"] == "rob"
    assert saved.request["new_to_me"] == 0.8
    assert "Four Tet - Two Thousand and Seventeen" in saved.request["songs"]


@pytest.mark.parametrize(
    "body",
    [
        {"listenbrainz_username": "rob"},
        {"songs": "Burial - Archangel"},
    ],
)
def test_username_or_songs_alone_are_enough(monkeypatch, body):
    calls = fake_engine(monkeypatch, [TRACK])

    response = post_playlist(body)

    assert response.status_code == 200
    assert len(calls) == 1


def test_fifty_songs_is_fine(monkeypatch):
    fake_engine(monkeypatch, [TRACK])
    songs = "\n".join(f"Artist - Song {n}" for n in range(50)) + "\n\n\n"

    assert post_playlist({"songs": songs}).status_code == 200


def test_song_lines_drop_blanks_and_spaces():
    text = "  Burial - Archangel \n\n\t\nFour Tet - Baby\r\n"
    assert playlist_api.song_lines(text) == ["Burial - Archangel", "Four Tet - Baby"]


def test_full_windows_paste_gets_the_clear_message(monkeypatch):
    fake_engine(monkeypatch, [TRACK])
    line = "A" * 200
    fifty = "\r\n\r\n".join([line] * 50)
    fifty_one = "\r\n\r\n".join([line] * 51)

    assert post_playlist({"songs": fifty}).status_code == 200
    response = post_playlist({"songs": fifty_one})
    assert response.status_code == 422
    assert "Paste up to 50 songs" in response.text


@pytest.mark.parametrize(
    ("slider", "popularity", "expected"),
    [
        (0.5, "niche", 0.8),  # "nothing too famous" moves the slider up
        (0.9, "niche", 0.9),  # but never back down
        (0.5, "popular", 0.2),  # "hits" moves it down
        (0.1, "popular", 0.1),  # but never back up
        (0.5, None, 0.5),  # no popularity words: the slider as set
    ],
)
def test_popularity_words_move_the_slider(
    monkeypatch, parser, slider, popularity, expected
):
    calls = fake_engine(monkeypatch, [TRACK])
    parser.result = ParsedRequest(seed_artists=["Burial"], popularity=popularity)

    response = post_playlist({"request": "like Burial", "niche": slider})

    assert response.status_code == 200
    assert calls[0]["niche"] == expected
    # Popularity words aren't something we "can't do yet".
    assert response.json()["unsupported"] == []


def test_gemini_sees_the_typed_artists(monkeypatch, parser):
    fake_engine(monkeypatch, [TRACK])

    post_playlist({"artists": [" Fela Kuti "], "request": "something to dance to"})

    assert parser.texts == ["something to dance to"]
    assert parser.artists == [["Fela Kuti"]]


def test_reason_is_explained_from_the_evidence(monkeypatch, parser):
    explained = TRACK.model_copy(
        update={
            "evidence": Evidence(
                similar_to="Four Tet", match_rank=2, listeners=6270, mood_match=True
            )
        }
    )
    fake_engine(monkeypatch, [explained])
    parser.result = ParsedRequest(seed_artists=["Four Tet"], mood="late night")

    response = post_playlist({"request": "Four Tet for late night"})

    expected = "Similar to Four Tet, and fits “late night”"
    assert response.json()["tracks"][0]["reason"] == expected
    assert get_saved(response.json()["id"]).tracks[0]["reason"] == expected


def test_taste_inputs_reach_the_engine(monkeypatch):
    calls = fake_engine(monkeypatch, [TRACK])

    post_playlist(
        {
            "listenbrainz_username": " rob ",
            "new_to_me": 0.6,
            "songs": "Burial - Archangel\n\n Four Tet - Baby \n",
        }
    )

    assert calls[0]["username"] == "rob"
    assert calls[0]["new_to_me"] == 0.6
    assert calls[0]["songs"] == ["Burial - Archangel", "Four Tet - Baby"]


def test_no_taste_inputs_send_none(monkeypatch):
    calls = fake_engine(monkeypatch, [TRACK])

    post_playlist({"artists": ["Burial"]})

    assert calls[0]["username"] is None
    assert calls[0]["new_to_me"] == 0.0
    assert calls[0]["songs"] is None


def test_made_from_is_saved(monkeypatch):
    fake_engine(monkeypatch, [TRACK], made_from=["Burial", "Four Tet"])

    response = post_playlist({"songs": "Burial - Archangel"})

    assert get_saved(response.json()["id"]).made_from == ["Burial", "Four Tet"]
    shared = client.get(f"/playlists/{response.json()['id']}").json()
    assert shared["made_from"] == ["Burial", "Four Tet"]


@pytest.mark.parametrize(
    ("body", "why_empty", "words"),
    [
        (
            {"listenbrainz_username": "nobody"},
            "no_user",
            "couldn't find that ListenBrainz",
        ),
        ({"listenbrainz_username": "newbie"}, "no_user_stats", "hasn't worked out"),
        ({"songs": "not a song"}, "no_seeds", "couldn't match any of those songs"),
        ({"request": "something"}, "no_seeds", "Try naming an artist"),
    ],
)
def test_taste_input_empty_messages(monkeypatch, body, why_empty, words):
    fake_engine(monkeypatch, [], why_empty=why_empty)

    response = post_playlist(body)

    assert response.status_code == 422
    assert words in response.json()["detail"]


# Refining a saved playlist: POST /playlists/{id}/refine

TRACK_TWO = TRACK.model_copy(
    update={
        "recording_mbid": "0b3f6f4b-6a1a-4bd3-9c4f-6b8a52b1f0a1",
        "recording_name": "Near Dark",
    }
)


def refine(playlist_id: str, text: str):
    response = client.post(f"/playlists/{playlist_id}/refine", json={"request": text})
    if response.status_code == 200:
        created_ids.append(response.json()["id"])
    return response


def make_original(monkeypatch, parser, body: dict) -> str:
    fake_engine(monkeypatch, [TRACK, TRACK_TWO])
    parser.result = ParsedRequest(seed_artists=body.get("artists", []))
    response = post_playlist(body)
    assert response.status_code == 200
    return response.json()["id"]


def test_refine_makes_a_new_playlist_from_the_original(monkeypatch, parser):
    original_id = make_original(
        monkeypatch,
        parser,
        {
            "artists": ["Burial"],
            "request": "late night",
            "niche": 0.3,
            "listenbrainz_username": "rob",
            "new_to_me": 0.5,
            "songs": "Four Tet - Baby",
        },
    )
    calls = fake_engine(monkeypatch, [TRACK])
    parser.result = ParsedRequest(seed_artists=["Burial"], mood="late night, upbeat")

    response = refine(original_id, " more upbeat ")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] != original_id
    assert body["parse_failed"] is False
    # Gemini read the original request, the typed artists and the change.
    assert parser.texts[-1] == "late night"
    assert parser.artists[-1] == ["Burial"]
    assert parser.changes[-1] == ["more upbeat"]
    # Everything else is built the same way as the original.
    assert calls[0]["niche"] == 0.3
    assert calls[0]["username"] == "rob"
    assert calls[0]["new_to_me"] == 0.5
    assert calls[0]["songs"] == ["Four Tet - Baby"]
    # The new playlist remembers where it came from; the shared page shows it.
    saved = get_saved(body["id"])
    assert saved.request["refinements"] == ["more upbeat"]
    assert saved.request["refined_from"] == original_id
    shared = client.get(f"/playlists/{body['id']}").json()
    assert shared["request"] == "late night"
    assert shared["refinements"] == ["more upbeat"]
    # The original is untouched.
    assert client.get(f"/playlists/{original_id}").json()["refinements"] == []


def test_refining_a_refined_playlist_keeps_every_change(monkeypatch, parser):
    original_id = make_original(monkeypatch, parser, {"artists": ["Burial"]})
    fake_engine(monkeypatch, [TRACK])
    first = refine(original_id, "more upbeat").json()["id"]

    response = refine(first, "no pop")

    assert response.status_code == 200
    assert parser.changes[-1] == ["more upbeat", "no pop"]
    assert parser.texts[-1] == ""
    shared = client.get(f"/playlists/{response.json()['id']}").json()
    assert shared["refinements"] == ["more upbeat", "no pop"]


def test_thumbed_down_songs_are_left_out(monkeypatch, parser):
    original_id = make_original(monkeypatch, parser, {"artists": ["Burial"]})
    client.put(
        f"/playlists/{original_id}/ratings/{TRACK.recording_mbid}",
        json={"thumbs_up": False},
    )
    client.put(
        f"/playlists/{original_id}/ratings/{TRACK_TWO.recording_mbid}",
        json={"thumbs_up": True},
    )
    fake_engine(monkeypatch, [TRACK, TRACK_TWO])

    response = refine(original_id, "more upbeat")

    ids = [t["recording_mbid"] for t in response.json()["tracks"]]
    assert ids == [TRACK_TWO.recording_mbid]


def test_change_artists_replace_the_typed_ones(monkeypatch, parser):
    original_id = make_original(monkeypatch, parser, {"artists": ["Burial"]})
    calls = fake_engine(monkeypatch, [TRACK])
    parser.result = ParsedRequest(seed_artists=["Bonobo"])

    refine(original_id, "like Bonobo instead")

    # On a refine, Gemini's list is the whole list (it kept or replaced the
    # typed artists), so Burial isn't put back in front.
    assert calls[0]["parsed"].seed_artists == ["Bonobo"]


def test_more_niche_moves_the_slider(monkeypatch, parser):
    original_id = make_original(
        monkeypatch, parser, {"artists": ["Burial"], "niche": 0.4}
    )
    calls = fake_engine(monkeypatch, [TRACK])
    parser.result = ParsedRequest(seed_artists=["Burial"], popularity="niche")

    refine(original_id, "more niche")

    assert calls[0]["niche"] == 0.8


def test_unknown_playlist_is_404(monkeypatch, parser):
    calls = fake_engine(monkeypatch, [TRACK])

    response = refine("doesNotExist", "more upbeat")

    assert response.status_code == 404
    assert calls == []


@pytest.mark.parametrize("text", ["", "   ", "x" * 301])
def test_bad_change_is_422(monkeypatch, parser, text):
    original_id = make_original(monkeypatch, parser, {"artists": ["Burial"]})

    response = refine(original_id, text)

    assert response.status_code == 422


def test_change_gemini_cant_read_is_503(monkeypatch, parser):
    original_id = make_original(monkeypatch, parser, {"artists": ["Burial"]})
    calls = fake_engine(monkeypatch, [TRACK])
    parser.result = None

    response = refine(original_id, "more upbeat")

    assert response.status_code == 503
    assert "couldn't read that change" in response.json()["detail"]
    assert calls == []


def test_refine_needs_the_gemini_key(monkeypatch, parser):
    original_id = make_original(monkeypatch, parser, {"artists": ["Burial"]})
    monkeypatch.setattr(settings, "gemini_api_key", "")

    assert refine(original_id, "more upbeat").status_code == 503


def test_refines_count_toward_the_rate_limit(monkeypatch, parser):
    monkeypatch.setattr(settings, "playlists_per_hour", 2)
    original_id = make_original(monkeypatch, parser, {"artists": ["Burial"]})
    fake_engine(monkeypatch, [TRACK])

    assert refine(original_id, "more upbeat").status_code == 200
    assert refine(original_id, "no pop").status_code == 429


def test_playlist_saved_without_a_request_is_too_old(monkeypatch, parser):
    fake_engine(monkeypatch, [TRACK])
    with SessionLocal() as db:
        old = SavedPlaylist(tracks=[TRACK.model_dump()], request=None)
        db.add(old)
        db.commit()
        created_ids.append(old.id)

    response = refine(old.id, "more upbeat")

    assert response.status_code == 422
    assert "too old to change" in response.json()["detail"]


def test_a_change_that_gives_the_same_songs_says_so(monkeypatch, parser):
    original_id = make_original(monkeypatch, parser, {"artists": ["Burial"]})
    fake_engine(monkeypatch, [TRACK, TRACK_TWO])
    parser.result = ParsedRequest(seed_artists=["Burial"], mood="upbeat")

    response = refine(original_id, "more upbeat")

    assert response.status_code == 200
    assert response.json()["unsupported"] == [
        "“more upbeat” (it didn't change the songs)"
    ]


def test_a_change_that_gives_new_songs_says_nothing(monkeypatch, parser):
    original_id = make_original(monkeypatch, parser, {"artists": ["Burial"]})
    other = TRACK.model_copy(
        update={"recording_mbid": "7d2a3c5e-1111-4222-8333-944455556666"}
    )
    fake_engine(monkeypatch, [other])
    parser.result = ParsedRequest(seed_artists=["Bonobo"])

    response = refine(original_id, "like Bonobo instead")

    assert response.json()["unsupported"] == []


@pytest.mark.parametrize(
    ("year_min", "year_max", "expected"),
    [
        (None, None, []),
        (1990, 1999, ["songs from the 1990s"]),
        (1980, 1984, ["songs from 1980 to 1984"]),
        (1985, 1995, ["songs from 1985 to 1995"]),
        (1999, 1999, ["songs from 1999"]),
        (2010, None, ["songs from 2010 on"]),
        (None, 1979, ["songs from 1979 or earlier"]),
    ],
)
def test_years_note(year_min, year_max, expected):
    assert playlist_api.years_note(year_min, year_max) == expected


def test_years_are_reported_until_the_engine_uses_them(monkeypatch, parser):
    fake_engine(monkeypatch, [TRACK])
    parser.result = ParsedRequest(
        tags=["synth-pop"], year_min=1980, year_max=1989, unsupported=["20 songs"]
    )

    response = post_playlist({"request": "80s synth stuff, 20 songs"})

    assert response.json()["unsupported"] == ["20 songs", "songs from the 1980s"]
    # Still saved, for when the engine can filter by year.
    saved = get_saved(response.json()["id"])
    assert saved.parsed_request["year_min"] == 1980


def test_years_from_a_refinement_are_reported(monkeypatch, parser):
    original_id = make_original(monkeypatch, parser, {"artists": ["Burial"]})
    other = TRACK.model_copy(
        update={"recording_mbid": "7d2a3c5e-1111-4222-8333-944455556666"}
    )
    fake_engine(monkeypatch, [other])
    parser.result = ParsedRequest(seed_artists=["Burial"], year_min=1990, year_max=1999)

    response = refine(original_id, "more 90s")

    assert response.json()["unsupported"] == ["songs from the 1990s"]
