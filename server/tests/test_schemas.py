from pathlib import Path
from app.engine.schemas import Playlist

SAMPLE_PATH = Path(__file__).resolve().parent / "data" / "sample_playlist.json"

def test_sample_playlist_matches_models():
    playlist = Playlist.model_validate_json(SAMPLE_PATH.read_text())
    assert len(playlist.tracks) > 0

