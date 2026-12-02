from pydantic import BaseModel

class Track(BaseModel):
    recording_mbid: str
    recording_name: str
    artist_mbid: str
    artist_name: str
    release_name: str | None = None
    caa_release_mbid: str | None = None
    reason: str


class Playlist(BaseModel):
    tracks: list[Track]


