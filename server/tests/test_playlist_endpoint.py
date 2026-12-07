import pytest
from fastapi.testclient import TestClient

from app.ai.schemas import ParsedRequest
from app.api import playlist as playlist_api
from app.config import settings
from app.db import SessionLocal
from app.engine.schemas import Playlist, Track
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
def has_token(monkeypatch):
    # CI has no ListenBrainz token, and the endpoint refuses to run without one.
    monkeypatch.setattr(settings, "listenbrainz_token", "test-token")


def fake_engine(monkeypatch, tracks):
    """Replace the engine where the endpoint uses it, and remember its input."""
    calls = []

    def fake_build_playlist(parsed: ParsedRequest, niche: float) -> Playlist:
        calls.append({"parsed": parsed, "niche": niche})
        return Playlist(tracks=tracks)

    monkeypatch.setattr(playlist_api, "build_playlist", fake_build_playlist)
    return calls


def test_creates_and_saves_playlist(monkeypatch):
    calls = fake_engine(monkeypatch, [TRACK])

    response = client.post(
        "/playlist", json={"artists": [" Four Tet ", "Burial"], "niche": 0.3}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"]
    assert body["tracks"] == [TRACK.model_dump()]
    # Names are trimmed and passed to the engine as seed artists, with the slider.
    assert calls[0]["parsed"].seed_artists == ["Four Tet", "Burial"]
    assert calls[0]["niche"] == 0.3

    with SessionLocal() as db:
        saved = db.get(SavedPlaylist, body["id"])
        assert saved is not None
        assert saved.tracks == [TRACK.model_dump()]
        assert saved.request == {"artists": ["Four Tet", "Burial"], "niche": 0.3}
        db.delete(saved)
        db.commit()


def test_niche_defaults_to_the_middle(monkeypatch):
    calls = fake_engine(monkeypatch, [TRACK])

    response = client.post("/playlist", json={"artists": ["Burial"]})

    assert response.status_code == 200
    assert calls[0]["niche"] == 0.5
    with SessionLocal() as db:
        db.delete(db.get(SavedPlaylist, response.json()["id"]))
        db.commit()


def test_no_tracks_returns_422_and_saves_nothing(monkeypatch):
    fake_engine(monkeypatch, [])
    with SessionLocal() as db:
        before = db.query(SavedPlaylist).count()

    response = client.post("/playlist", json={"artists": ["Not A Real Band"]})

    assert response.status_code == 422
    assert "couldn't find" in response.json()["detail"]
    with SessionLocal() as db:
        assert db.query(SavedPlaylist).count() == before


@pytest.mark.parametrize(
    "body",
    [
        {"artists": []},
        {"artists": ["   "]},
        {"artists": ["a", "b", "c", "d", "e", "f"]},
        {"artists": ["Burial"], "niche": 2},
    ],
)
def test_rejects_bad_input(monkeypatch, body):
    calls = fake_engine(monkeypatch, [TRACK])

    response = client.post("/playlist", json=body)

    assert response.status_code == 422
    assert calls == []


def test_missing_token_fails_loudly(monkeypatch):
    calls = fake_engine(monkeypatch, [TRACK])
    monkeypatch.setattr(settings, "listenbrainz_token", "")

    response = client.post("/playlist", json={"artists": ["Burial"]})

    assert response.status_code == 503
    assert calls == []
