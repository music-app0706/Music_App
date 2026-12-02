"""Engine v1: build a playlist from the artists the user named.

seed names -> MBIDs -> similar artists -> least popular first -> 2 songs each
"""

import httpx

from app.ai.schemas import ParsedRequest
from app.engine.resolve import resolve_artist
from app.engine.schemas import Playlist, Track
from app.sources.listenbrainz import (
    artist_popularity,
    artist_top_recordings,
    similar_artists,
)

SIMILAR_PER_SEED = 50
TRACKS_PER_ARTIST = 2
TARGET_TRACKS = 25


def resolve_seeds(names: list[str]) -> dict[str, str]:
    """Map each seed name we could find on MusicBrainz to its MBID."""
    seeds = {}
    for name in names:
        try:
            mbid = resolve_artist(name)
        except httpx.HTTPError:
            continue
        if mbid:
            seeds[name] = mbid
    return seeds


def find_candidates(seeds: dict[str, str]) -> dict[str, str]:
    """Map each candidate artist's MBID to the name of the seed that found it."""
    seed_mbids = set(seeds.values())
    candidates = {}
    for seed_name, seed_mbid in seeds.items():
        try:
            similar = similar_artists(seed_mbid)
        except httpx.HTTPError:
            continue
        for artist in similar[:SIMILAR_PER_SEED]:
            mbid = artist["artist_mbid"]
            # The user already knows the seeds, and the first seed to find
            # an artist gets the credit in the reason
            if mbid not in seed_mbids and mbid not in candidates:
                candidates[mbid] = seed_name
    return candidates


def get_popularity(mbids: list[str]) -> dict[str, int]:
    """Listener count for each artist. Missing artists sort last."""
    try:
        popularity = artist_popularity(mbids)
    except httpx.HTTPError:
        return {}
    return {mbid: users for mbid, users in popularity.items() if users is not None}


def to_track(rec: dict, artist_mbid: str, reason: str) -> Track:
    return Track(
        recording_mbid=rec["recording_mbid"],
        recording_name=rec["recording_name"],
        artist_mbid=artist_mbid,
        artist_name=rec.get("artist_name") or "Unknown artist",
        release_name=rec.get("release_name"),
        caa_release_mbid=rec.get("caa_release_mbid"),
        reason=reason,
    )


def pick_tracks(candidates: dict[str, str], popularity: dict[str, int]) -> list[Track]:
    """Least popular artists first, up to 2 new songs each, until the playlist is full."""
    ordered = sorted(candidates, key=lambda mbid: popularity.get(mbid, float("inf")))
    tracks = []
    seen = set()
    for mbid in ordered:
        try:
            recordings = artist_top_recordings(mbid)
        except httpx.HTTPError:
            continue
        new = [
            rec for rec in recordings
            if rec.get("recording_mbid") and rec.get("recording_name")
            and rec["recording_mbid"] not in seen
        ]
        reason = f"Similar to {candidates[mbid]}"
        for rec in new[:TRACKS_PER_ARTIST]:
            seen.add(rec["recording_mbid"])
            tracks.append(to_track(rec, mbid, reason))
        if len(tracks) >= TARGET_TRACKS:
            break
    return tracks[:TARGET_TRACKS]


def build_playlist(request: ParsedRequest) -> Playlist:
    """The one function the endpoint calls."""
    seeds = resolve_seeds(request.seed_artists)
    if not seeds:
        return Playlist(tracks=[])
    candidates = find_candidates(seeds)
    popularity = get_popularity(list(candidates))
    return Playlist(tracks=pick_tracks(candidates, popularity))
