from typing import Literal

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    # The facts behind a pick, for the explanation under it (#55)
    similar_to: str | None = None  # the seed that found it, None for genre-only picks
    match_rank: int | None = None  # 1 is that seed's closest match, None for genre-only picks
    listeners: int | None = None  # None when ListenBrainz has no count
    genres: list[str] = Field(default_factory=list)  # genres from the request the song matched
    mood_match: bool = False  # fits the mood, so it was moved forward


class Track(BaseModel):
    recording_mbid: str
    recording_name: str
    artist_mbid: str
    artist_name: str
    release_name: str | None = None
    caa_release_mbid: str | None = None
    reason: str
    evidence: Evidence | None = None


class Playlist(BaseModel):
    tracks: list[Track]
    # Why tracks is empty: none of the seed artists were found, looking them
    # up failed (so trying again may work), nothing similar came back, the
    # genre filters left nothing, or the username was the only way in and
    # ListenBrainz has no such user or no stats for it yet
    why_empty: Literal[
        "no_seeds", "lookup_failed", "no_similar", "no_genre_match", "no_user", "no_user_stats"
    ] | None = None
    # For "Made from": the seed artists that were used, whether typed, from
    # pasted songs or from the username, or the genres for a playlist made
    # without artists
    made_from: list[str] = Field(default_factory=list)
    # Problems that didn't stop the playlist, for the endpoint to mention: the
    # username wasn't found or has no stats yet, or some artists couldn't be
    # looked up
    notes: list[Literal["no_user", "no_user_stats", "lookup_failed"]] = Field(default_factory=list)

