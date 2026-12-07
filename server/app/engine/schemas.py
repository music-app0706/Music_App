from typing import Literal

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
    # Why tracks is empty: none of the seed artists were found, nothing
    # similar came back, or the genre filters left nothing
    why_empty: Literal["no_seeds", "no_similar", "no_genre_match"] | None = None

