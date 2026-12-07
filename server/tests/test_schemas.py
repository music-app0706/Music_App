from pathlib import Path
from app.engine.schemas import Evidence, Playlist, Track

SAMPLE_PATH = Path(__file__).resolve().parent / "data" / "sample_playlist.json"

TRACK = {
    "recording_mbid": "r1",
    "recording_name": "Archangel",
    "artist_mbid": "a1",
    "artist_name": "Burial",
    "reason": "Similar to Four Tet",
}

def test_sample_playlist_matches_models():
    playlist = Playlist.model_validate_json(SAMPLE_PATH.read_text())
    assert len(playlist.tracks) > 0


def test_track_saved_before_evidence_still_loads():
    assert Track.model_validate(TRACK).evidence is None


def test_evidence_survives_saving():
    evidence = Evidence(similar_to="Four Tet", match_rank=3, listeners=6270, genres=["future garage"], mood_match=True)
    track = Track(**TRACK, evidence=evidence)
    assert Track.model_validate_json(track.model_dump_json()) == track
