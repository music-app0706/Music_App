"""Engine v1: build a playlist from the artists, songs, username or genres the user gave.

seed names -> MBIDs -> similar artists -> genre filters -> sort by the niche slider -> 2 songs each
pasted songs or a username -> the artists they lead or play most -> the same steps as seed names
genres only -> songs tagged with them -> their artists -> the same steps from genre filters on
"""

import math
from collections.abc import Callable, Set

import httpx

from app.ai.schemas import ParsedRequest
from app.engine.genres import allowed, main_genres, matches_any, song_genres
from app.engine.resolve import resolve_artist
from app.engine.schemas import Evidence, Playlist, Track
from app.engine.taste import Taste, from_songs, from_user
from app.sources.listenbrainz import (
    METADATA_PER_CALL,
    artist_popularity,
    artist_tags,
    artist_top_recordings,
    recording_artists,
    similar_artists,
    tag_radio,
)

SIMILAR_PER_SEED = 50
TRACKS_PER_ARTIST = 2
TARGET_TRACKS = 25


def resolve_seeds(names: list[str]) -> tuple[dict[str, str], list[str]]:
    """Map each seed name we could find on MusicBrainz to its MBID, and list
    the names whose lookup failed, since those may be found if tried again."""
    seeds = {}
    failed = []
    for name in names:
        try:
            mbid = resolve_artist(name)
        except httpx.HTTPError:
            failed.append(name)
            continue
        if mbid:
            seeds[name] = mbid
    return seeds, failed


def find_candidates(seeds: dict[str, str]) -> dict[str, dict]:
    """Map each candidate artist's MBID to the seed that found it, how close
    a match it is, and the reason shown under its songs. Rank 0 is that
    seed's closest match.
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
                candidates[mbid] = {"seed": seed_name, "rank": rank, "reason": f"Similar to {seed_name}"}
    return candidates


def find_tag_candidates(tags: list[str]) -> dict[str, dict]:
    """Candidates for a request with genres but no artists: the artists behind
    songs tagged with any of those genres. Songs with the most genre votes go
    first, and each artist ranks by their first song. Rank 0 is the strongest.

    Ranks are spread over 0 to SIMILAR_PER_SEED, like one seed's list, so
    closeness counts as much in order_candidates as it does for seeds.
    """
    try:
        songs = tag_radio(tags)
    except httpx.HTTPError:
        return {}
    songs = sorted(songs, key=lambda song: song.get("tag_count", 0), reverse=True)
    song_mbids = [song["recording_mbid"] for song in songs if song.get("recording_mbid")]
    artist_of = {}
    for start in range(0, len(song_mbids), METADATA_PER_CALL):
        try:
            artist_of |= recording_artists(song_mbids[start:start + METADATA_PER_CALL])
        except httpx.HTTPError:
            continue
    reason = "Tagged " + " or ".join(tags)
    artists = list(dict.fromkeys(artist_of[mbid] for mbid in song_mbids if mbid in artist_of))
    return {
        mbid: {"rank": position * SIMILAR_PER_SEED / len(artists), "reason": reason}
        for position, mbid in enumerate(artists)
    }


def get_popularity(mbids: list[str]) -> dict[str, int]:
    """Listener count for each artist. Missing artists sort last."""
    try:
        popularity = artist_popularity(mbids)
    except httpx.HTTPError:
        return {}
    return {mbid: users for mbid, users in popularity.items() if users is not None}


def get_genres(mbids: list[str]) -> dict[str, set[str]]:
    """Each artist's main genres, METADATA_PER_CALL artists per call. A failed
    call only loses the genres of the artists in it."""
    genres = {}
    for start in range(0, len(mbids), METADATA_PER_CALL):
        try:
            votes = artist_tags(mbids[start:start + METADATA_PER_CALL])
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


def leads(song: dict, artist_mbid: str) -> bool:
    """Whether the artist is credited first on the song. An artist's top songs
    include ones they're only featured on, usually by someone more famous."""
    credits = song.get("artist_mbids") or []
    return not credits or credits[0] == artist_mbid


def to_track(rec: dict, artist_mbid: str, reason: str, evidence: Evidence | None = None) -> Track:
    return Track(
        recording_mbid=rec["recording_mbid"],
        recording_name=rec["recording_name"],
        artist_mbid=artist_mbid,
        artist_name=rec.get("artist_name") or "Unknown artist",
        release_name=rec.get("release_name"),
        caa_release_mbid=rec.get("caa_release_mbid"),
        reason=reason,
        evidence=evidence,
    )


def pick_tracks(
    ordered: list[str],
    candidates: dict[str, dict],
    keep: Callable[[dict, str], bool] | None = None,
    explain: Callable[[dict, str], Evidence] | None = None,
    known: Set[str] = frozenset(),
    max_known: int = TARGET_TRACKS,
) -> list[Track]:
    """Up to 2 new songs per artist, in order, until the playlist is full.
    keep(song, artist_mbid) can turn a song down, like one in the wrong genre.
    explain(song, artist_mbid) gives the facts behind a pick. At most max_known
    songs come from artists in known, and the rest of those artists are skipped."""
    tracks = []
    seen = set()
    known_picked = 0
    for mbid in ordered:
        room = max_known - known_picked if mbid in known else TRACKS_PER_ARTIST
        if room <= 0:
            continue
        try:
            recordings = artist_top_recordings(mbid)
        except httpx.HTTPError:
            continue
        new = [
            rec for rec in recordings
            if rec.get("recording_mbid") and rec.get("recording_name")
            and rec["recording_mbid"] not in seen
            and leads(rec, mbid)
            and (keep is None or keep(rec, mbid))
        ]
        reason = candidates[mbid]["reason"]
        for rec in new[:min(TRACKS_PER_ARTIST, room)]:
            seen.add(rec["recording_mbid"])
            tracks.append(to_track(rec, mbid, reason, explain(rec, mbid) if explain else None))
            if mbid in known:
                known_picked += 1
        if len(tracks) >= TARGET_TRACKS:
            break
    return tracks[:TARGET_TRACKS]


def build_playlist(
    request: ParsedRequest,
    niche: float = 1.0,
    username: str | None = None,
    new_to_me: float = 0.0,
    songs: list[str] | None = None,
) -> Playlist:
    """The one function the endpoint calls.

    niche comes from the "How niche?" slider: 0 is closest matches first,
    1 is least popular first. Genres the user named (tags) or ruled out
    (exclude_tags) filter artists and songs. Genres that fit the mood
    (mood_tags) only move matching artists forward.

    The seeds are the artists the user named, or else the 5 who lead the most
    pasted songs, or else the 5 their ListenBrainz username plays most.
    Without any of those, the named genres find the artists instead, or the
    mood's genres if none were named. Every song then has to be in one of them.

    new_to_me comes from the "New to me" slider: at least that share of the
    songs are by artists the user doesn't know, judging by their username and
    pasted songs. 0 does nothing and 1 leaves out every artist they know.
    """
    pasted = from_songs(songs or [])
    user: Taste | None = Taste({}, set())
    notes = []
    # The username is only needed for its seeds or for "New to me"
    if username and (new_to_me > 0 or not (request.seed_artists or pasted.seeds)):
        user = from_user(username)
        if user is None:
            notes.append("no_user")
        elif not user.known:
            notes.append("no_user_stats")
    known = pasted.known | (user.known if user else set())

    if request.seed_artists:
        seeds, failed = resolve_seeds(request.seed_artists)
        if not seeds:
            return Playlist(tracks=[], why_empty="lookup_failed" if failed else "no_seeds")
        if failed:
            notes.append("lookup_failed")
    else:
        seeds = pasted.seeds or (user.seeds if user else {})

    if seeds:
        candidates = find_candidates(seeds)
        if not candidates:
            return Playlist(tracks=[], why_empty="no_similar")
        wanted = request.tags
        made_from = list(seeds)
    else:
        wanted = request.tags or request.mood_tags
        if not wanted:
            if username:
                return Playlist(tracks=[], why_empty="no_user_stats" if user else "no_user")
            return Playlist(tracks=[], why_empty="no_seeds")
        candidates = find_tag_candidates(wanted)
        if not candidates:
            return Playlist(tracks=[], why_empty="no_genre_match")
        made_from = list(wanted)

    genres = {}
    if wanted or request.exclude_tags or request.mood_tags:
        genres = get_genres(list(candidates))
    filtering = bool(wanted or request.exclude_tags)

    def fits_genres(song: dict, mbid: str) -> bool:
        return allowed(song_genres(song, genres.get(mbid, set())), wanted, request.exclude_tags)

    # The user knows the seeds, so skip songs they're featured on too. At
    # "New to me" 1, the same goes for every artist they know
    skip = set(seeds.values()) | (known if new_to_me >= 1 else set())

    def keep(song: dict, mbid: str) -> bool:
        if skip & set(song.get("artist_mbids") or []):
            return False
        return not filtering or fits_genres(song, mbid)

    if filtering:
        candidates = {
            mbid: info for mbid, info in candidates.items()
            if allowed(genres.get(mbid, set()), wanted, request.exclude_tags)
        }
    popularity = get_popularity(list(candidates))

    def explain(song: dict, mbid: str) -> Evidence:
        info = candidates[mbid]
        tagged = song_genres(song, genres.get(mbid, set()))
        return Evidence(
            similar_to=info.get("seed"),
            match_rank=info["rank"] + 1 if "seed" in info else None,
            listeners=popularity.get(mbid),
            genres=[genre for genre in wanted if matches_any(tagged, [genre])],
            mood_match=matches_any(genres.get(mbid, set()), request.mood_tags),
        )

    ordered = mood_first(order_candidates(candidates, popularity, niche), genres, request.mood_tags)
    max_known = TARGET_TRACKS - math.ceil(new_to_me * TARGET_TRACKS)
    tracks = pick_tracks(ordered, candidates, keep=keep, explain=explain, known=known, max_known=max_known)
    if tracks:
        return Playlist(tracks=tracks, made_from=made_from, notes=notes)
    return Playlist(tracks=[], why_empty="no_genre_match" if filtering else "no_similar")
