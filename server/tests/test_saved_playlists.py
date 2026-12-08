"""Tests for share links (GET /playlists/{id}) and thumbs up/down (ratings).

These use the real Postgres database (the CI one, or `docker compose up -d db`
locally). Each test saves its own playlists and deletes only those.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.db import SessionLocal
from app.main import app
from app.models import Rating, SavedPlaylist

client = TestClient(app)

ARCHANGEL = "e66b1022-d2d4-4d92-8916-72970de6426e"
GHOST_HARDWARE = "1ceb8b3d-fc7b-4b05-902f-2fec4170b9cd"
NOT_IN_PLAYLIST = "2d4fc761-550b-417c-a84d-65cdf3b8b844"

TRACKS = [
    {
        "recording_mbid": ARCHANGEL,
        "recording_name": "Archangel",
        "artist_mbid": "9ddce51c-2b75-4b3e-ac8c-1db09e7c89c6",
        "artist_name": "Burial",
        "release_name": "Untrue",
        "caa_release_mbid": "e08c3db9-fc33-4d4e-b8b7-818d34228bef",
        "reason": "Similar to Four Tet",
    },
    {
        "recording_mbid": GHOST_HARDWARE,
        "recording_name": "Ghost Hardware",
        "artist_mbid": "9ddce51c-2b75-4b3e-ac8c-1db09e7c89c6",
        "artist_name": "Burial",
        "release_name": None,
        "caa_release_mbid": None,
        "reason": "Similar to Four Tet",
    },
]

# Ids of playlists the tests saved, so only those get deleted.
created_ids: list[str] = []


def save_playlist(
    request: dict | None = None,
    parsed_request: dict | None = None,
    made_from: list[str] | None = None,
) -> str:
    """Save a playlist straight to the database and return its share code."""
    with SessionLocal() as db:
        playlist = SavedPlaylist(
            tracks=TRACKS, request=request, parsed_request=parsed_request, made_from=made_from
        )
        db.add(playlist)
        db.commit()
        created_ids.append(playlist.id)
        return playlist.id


@pytest.fixture(autouse=True)
def delete_created_playlists():
    """Delete playlists a test saved (and so their ratings), even when it fails."""
    yield
    with SessionLocal() as db:
        db.execute(delete(SavedPlaylist).where(SavedPlaylist.id.in_(created_ids)))
        db.commit()
    created_ids.clear()


def rating_count(playlist_id: str) -> int:
    with SessionLocal() as db:
        return db.scalar(
            select(func.count()).select_from(Rating).where(Rating.playlist_id == playlist_id)
        )


# --- Share links -----------------------------------------------------------


def test_get_saved_playlist():
    playlist_id = save_playlist(
        {"artists": ["Burial", "Four Tet"], "request": "late night", "niche": 0.7}
    )

    response = client.get(f"/playlists/{playlist_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == playlist_id
    assert [t["recording_name"] for t in body["tracks"]] == ["Archangel", "Ghost Hardware"]
    assert body["made_from"] == ["Burial", "Four Tet"]
    assert body["request"] == "late night"
    assert body["ratings"] == {}
    assert body["created_at"]


def test_made_from_column_comes_first():
    # Typed with a typo; the engine only found the real artists.
    playlist_id = save_playlist(
        {"artists": ["Burial", "Qzxvw Plorkent"], "request": "", "niche": 0.5},
        {"seed_artists": ["Burial", "Qzxvw Plorkent"]},
        made_from=["Burial"],
    )

    body = client.get(f"/playlists/{playlist_id}").json()

    assert body["made_from"] == ["Burial"]


def test_made_from_can_be_genres():
    playlist_id = save_playlist(
        {"artists": [], "request": "shoegaze", "niche": 0.5},
        {"seed_artists": []},
        made_from=["shoegaze"],
    )

    body = client.get(f"/playlists/{playlist_id}").json()

    assert body["made_from"] == ["shoegaze"]


def test_older_playlists_fall_back_to_what_the_engine_used():
    # Typed nothing, but Gemini found two artists in the mood text.
    playlist_id = save_playlist(
        {"artists": [], "request": "like Burial and Four Tet", "niche": 0.5},
        {"seed_artists": ["Burial", "Four Tet"]},
    )

    body = client.get(f"/playlists/{playlist_id}").json()

    assert body["made_from"] == ["Burial", "Four Tet"]
    assert body["request"] == "like Burial and Four Tet"


def test_playlist_without_saved_request_still_loads():
    playlist_id = save_playlist(request=None)

    body = client.get(f"/playlists/{playlist_id}").json()

    assert body["made_from"] == []
    assert body["request"] == ""


def test_unknown_playlist_is_404():
    response = client.get("/playlists/doesNotExist")

    assert response.status_code == 404
    assert response.json()["detail"] == "We couldn't find that playlist."


# --- Thumbs up/down --------------------------------------------------------


def test_thumbs_up_shows_in_the_playlist():
    playlist_id = save_playlist()

    response = client.put(
        f"/playlists/{playlist_id}/ratings/{ARCHANGEL}", json={"thumbs_up": True}
    )

    assert response.status_code == 200
    assert response.json() == {"recording_mbid": ARCHANGEL, "thumbs_up": True}
    assert client.get(f"/playlists/{playlist_id}").json()["ratings"] == {ARCHANGEL: True}


def test_rating_again_changes_it_instead_of_failing():
    playlist_id = save_playlist()
    url = f"/playlists/{playlist_id}/ratings/{ARCHANGEL}"

    client.put(url, json={"thumbs_up": True})
    response = client.put(url, json={"thumbs_up": False})

    assert response.status_code == 200
    assert client.get(f"/playlists/{playlist_id}").json()["ratings"] == {ARCHANGEL: False}
    assert rating_count(playlist_id) == 1


def test_each_song_has_its_own_rating():
    playlist_id = save_playlist()

    client.put(f"/playlists/{playlist_id}/ratings/{ARCHANGEL}", json={"thumbs_up": True})
    client.put(f"/playlists/{playlist_id}/ratings/{GHOST_HARDWARE}", json={"thumbs_up": False})

    ratings = client.get(f"/playlists/{playlist_id}").json()["ratings"]
    assert ratings == {ARCHANGEL: True, GHOST_HARDWARE: False}


def test_cant_rate_a_song_that_isnt_in_the_playlist():
    playlist_id = save_playlist()

    response = client.put(
        f"/playlists/{playlist_id}/ratings/{NOT_IN_PLAYLIST}", json={"thumbs_up": True}
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "That song isn't in this playlist."
    assert rating_count(playlist_id) == 0


def test_cant_rate_in_an_unknown_playlist():
    response = client.put(f"/playlists/doesNotExist/ratings/{ARCHANGEL}", json={"thumbs_up": True})

    assert response.status_code == 404


def test_bad_recording_id_is_422():
    playlist_id = save_playlist()

    response = client.put(f"/playlists/{playlist_id}/ratings/abc", json={"thumbs_up": True})

    assert response.status_code == 422


def test_missing_thumbs_up_is_422():
    playlist_id = save_playlist()

    response = client.put(f"/playlists/{playlist_id}/ratings/{ARCHANGEL}", json={})

    assert response.status_code == 422


def test_delete_takes_the_rating_back():
    playlist_id = save_playlist()
    url = f"/playlists/{playlist_id}/ratings/{ARCHANGEL}"
    client.put(url, json={"thumbs_up": True})

    response = client.delete(url)

    assert response.status_code == 204
    assert client.get(f"/playlists/{playlist_id}").json()["ratings"] == {}


def test_deleting_a_rating_that_isnt_there_is_fine():
    playlist_id = save_playlist()

    response = client.delete(f"/playlists/{playlist_id}/ratings/{ARCHANGEL}")

    assert response.status_code == 204
