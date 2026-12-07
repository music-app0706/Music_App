"""Engine v1: build a playlist from the artists the user named.

seed names -> MBIDs -> similar artists -> genre filters -> sort by the niche slider -> 2 songs each
"""

from collections.abc import Callable

import httpx

from app.ai.schemas import ParsedRequest
from app.engine.genres import allowed, main_genres, matches_any, song_genres
from app.engine.resolve import resolve_artist
from app.engine.schemas import Playlist, Track
from app.sources.listenbrainz import (
    TAGS_PER_CALL,
    artist_popularity,
    artist_tags,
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


def get_genres(mbids: list[str]) -> dict[str, set[str]]:
    """Each artist's main genres, TAGS_PER_CALL artists per call. A failed
    call only loses the genres of the artists in it."""
    genres = {}
    for start in range(0, len(mbids), TAGS_PER_CALL):
        try:
            votes = artist_tags(mbids[start:start + TAGS_PER_CALL])
        except httpx.HTTPError:
            continue
        for mbid, artist_votes in votes.items():
            genres[mbid] = main_genres(artist_votes)
    return genres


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


def mood_first(ordered: list[str], genres: dict[str, set[str]], mood_tags: list[str]) -> list[str]:
    """Artists in a genre that fits the mood move to the front. Both groups
    keep their order, and nobody is dropped."""
    return sorted(ordered, key=lambda mbid: not matches_any(genres.get(mbid, set()), mood_tags))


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


def pick_tracks(
    ordered: list[str],
    candidates: dict[str, dict],
    keep: Callable[[dict, str], bool] | None = None,
) -> list[Track]:
    """Up to 2 new songs per artist, in order, until the playlist is full.
    keep(song, artist_mbid) can turn a song down, like one in the wrong genre."""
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
            and (keep is None or keep(rec, mbid))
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
    1 is least popular first. Genres the user named (tags) or ruled out
    (exclude_tags) filter artists and songs. Genres that fit the mood
    (mood_tags) only move matching artists forward.
    """
    seeds = resolve_seeds(request.seed_artists)
    if not seeds:
        return Playlist(tracks=[], why_empty="no_seeds")
    candidates = find_candidates(seeds)
    if not candidates:
        return Playlist(tracks=[], why_empty="no_similar")

    genres = {}
    if request.tags or request.exclude_tags or request.mood_tags:
        genres = get_genres(list(candidates))
    filtering = bool(request.tags or request.exclude_tags)

    def fits_genres(song: dict, mbid: str) -> bool:
        return allowed(song_genres(song, genres.get(mbid, set())), request.tags, request.exclude_tags)

    if filtering:
        candidates = {
            mbid: info for mbid, info in candidates.items()
            if allowed(genres.get(mbid, set()), request.tags, request.exclude_tags)
        }
    popularity = get_popularity(list(candidates))
    ordered = mood_first(order_candidates(candidates, popularity, niche), genres, request.mood_tags)
    tracks = pick_tracks(ordered, candidates, keep=fits_genres if filtering else None)
    if tracks:
        return Playlist(tracks=tracks)
    return Playlist(tracks=[], why_empty="no_genre_match" if filtering else "no_similar")
