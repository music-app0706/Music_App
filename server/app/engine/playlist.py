"""Engine v1: build a playlist from the artists the user named.

seed names -> MBIDs -> similar artists -> sort by the niche slider -> 2 songs each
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


def find_candidates(seeds: dict[str, str]) -> dict[str, dict]:
    """Map each candidate artist's MBID to the seed that found it and how
    close a match it is. Rank 0 is that seed's closest match.
    """
    seed_mbids = set(seeds.values())
    candidates = {}
    for seed_name, seed_mbid in seeds.items():
        try:
            similar = similar_artists(seed_mbid)
        except httpx.HTTPError:
            continue
        for rank, artist in enumerate(similar[:SIMILAR_PER_SEED]):
            mbid = artist["artist_mbid"]
            # The user already knows the seeds
            if mbid in seed_mbids:
                continue
            # Keep the seed it matches best. On a tie, the first seed keeps it
            if mbid not in candidates or rank < candidates[mbid]["rank"]:
                candidates[mbid] = {"seed": seed_name, "rank": rank}
    return candidates


def get_popularity(mbids: list[str]) -> dict[str, int]:
    """Listener count for each artist. Missing artists sort last."""
    try:
        popularity = artist_popularity(mbids)
    except httpx.HTTPError:
        return {}
    return {mbid: users for mbid, users in popularity.items() if users is not None}


def order_candidates(candidates: dict[str, dict], popularity: dict[str, int], niche: float) -> list[str]:
    """Sort candidates by a mix of how unknown they are and how close a match.

    niche=1 puts the least popular first, niche=0 puts the closest matches
    first. Both become positions from 0 to 1, so neither one swamps the other.
    """
    by_listeners = sorted(candidates, key=lambda mbid: popularity.get(mbid, float("inf")))
    obscurity = {mbid: i / len(by_listeners) for i, mbid in enumerate(by_listeners)}

    def score(mbid: str) -> float:
        closeness = candidates[mbid]["rank"] / SIMILAR_PER_SEED
        return niche * obscurity[mbid] + (1 - niche) * closeness

    return sorted(candidates, key=score)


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


def pick_tracks(ordered: list[str], candidates: dict[str, dict]) -> list[Track]:
    """Up to 2 new songs per artist, in order, until the playlist is full."""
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
        reason = f"Similar to {candidates[mbid]['seed']}"
        for rec in new[:TRACKS_PER_ARTIST]:
            seen.add(rec["recording_mbid"])
            tracks.append(to_track(rec, mbid, reason))
        if len(tracks) >= TARGET_TRACKS:
            break
    return tracks[:TARGET_TRACKS]


def build_playlist(request: ParsedRequest, niche: float = 1.0) -> Playlist:
    """The one function the endpoint calls.

    niche comes from the "How niche?" slider: 0 is closest matches first,
    1 is least popular first.
    """
    seeds = resolve_seeds(request.seed_artists)
    if not seeds:
        return Playlist(tracks=[])
    candidates = find_candidates(seeds)
    popularity = get_popularity(list(candidates))
    ordered = order_candidates(candidates, popularity, niche)
    return Playlist(tracks=pick_tracks(ordered, candidates))
