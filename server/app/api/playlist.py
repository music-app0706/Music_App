import logging
import math
from typing import Annotated, Self

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import (
    BaseModel,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.explain import explain
from app.ai.parser import parse_request
from app.ai.schemas import ParsedRequest
from app.api.rate_limit import client_ip, playlist_limiter
from app.config import settings
from app.db import get_db
from app.engine.playlist import build_playlist
from app.engine.schemas import Track
from app.models import Rating, SavedPlaylist

logger = logging.getLogger(__name__)

router = APIRouter()

MAX_SEEDS = 5

# One artist name as typed: spaces trimmed, never blank.
ArtistName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
# What the user typed in the mood box: spaces trimmed, may be empty.
RequestText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
# A ListenBrainz username: spaces trimmed, may be empty.
Username = Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)]

MAX_SONGS = 50
MAX_SONG_LINE = 200


def song_lines(text: str) -> list[str]:
    """The pasted-songs box as one song per line, without blank lines."""
    return [line.strip() for line in text.splitlines() if line.strip()]


class PlaylistRequest(BaseModel):
    artists: list[ArtistName] = Field(default_factory=list, max_length=MAX_SEEDS)
    # The "What are you in the mood for?" box, in the user's own words.
    request: RequestText = ""
    # The "How niche?" slider: 0 is closest matches first, 1 is least popular first.
    niche: float = Field(default=0.5, ge=0, le=1)
    # Their ListenBrainz username, to use their listening history.
    listenbrainz_username: Username = ""
    # The "New to me" slider: 0 is no effect, 1 leaves out every artist they
    # already know (their top ListenBrainz artists and pasted songs' artists).
    new_to_me: float = Field(default=0.0, ge=0, le=1)
    # The pasted-songs box as typed, one song per line ("Artist - Title").
    # The hard cap only stops huge pastes. It leaves room for blank lines and
    # Windows line endings, so the 50-song and 200-character checks below
    # are the ones a real paste runs into, with their clearer messages.
    songs: str = Field(default="", max_length=MAX_SONGS * MAX_SONG_LINE * 2)

    @field_validator("songs")
    @classmethod
    def songs_fit(cls, text: str) -> str:
        lines = song_lines(text)
        if len(lines) > MAX_SONGS:
            raise ValueError(f"Paste up to {MAX_SONGS} songs.")
        if any(len(line) > MAX_SONG_LINE for line in lines):
            raise ValueError(f"Each song can be up to {MAX_SONG_LINE} characters.")
        return text

    @model_validator(mode="after")
    def needs_some_input(self) -> Self:
        if not (
            self.artists
            or self.request
            or self.listenbrainz_username
            or song_lines(self.songs)
        ):
            raise ValueError(
                "Name an artist, say what you're in the mood for, "
                "add your ListenBrainz username or paste some songs."
            )
        return self


class PlaylistResponse(BaseModel):
    id: str
    tracks: list[Track]
    # Parts of the request we can't do yet ("instrumental only", "20 songs"),
    # so the page can tell the user.
    unsupported: list[str] = Field(default_factory=list)
    # True when the request text couldn't be read and only the artists were used.
    parse_failed: bool = False


def merge_artists(typed: list[str], found: list[str]) -> tuple[list[str], list[str]]:
    """Typed artists first, then ones found in the text, without repeats.

    Returns the first MAX_SEEDS, and the ones that didn't fit.
    """
    merged: dict[str, str] = {}
    for name in typed + found:
        name = name.strip()
        if name:
            merged.setdefault(name.casefold(), name)
    names = list(merged.values())
    return names[:MAX_SEEDS], names[MAX_SEEDS:]


# What to tell the user when the engine finds nothing, by Playlist.why_empty.
EMPTY_MESSAGES = {
    "no_seeds": "We couldn't find any of those artists. Check the spelling.",
    "no_similar": "We couldn't find music similar to those artists. Try another artist.",
    "no_genre_match": (
        "Nothing similar to those artists fits the genres you asked for. "
        "Try fewer genres or different artists."
    ),
}
NO_ARTISTS_MESSAGE = (
    "We couldn't make a playlist from that yet. Try naming an artist you like."
)
GENRES_ONLY_MESSAGE = (
    "We couldn't find songs in those genres. "
    "Try a different genre, or name an artist you like."
)
FALLBACK_MESSAGE = "We couldn't make a playlist from that. Try different artists."

# Words like "underground" or "hits" in the mood box move the niche slider
# at least this far toward their end. The slider still wins if it's further.
NICHE_WORDS_AT_LEAST = 0.8
POPULAR_WORDS_AT_MOST = 0.2


def niche_for(slider: float, popularity: str | None) -> float:
    """The niche value to build with: the slider, moved by the user's words."""
    if popularity == "niche":
        return max(slider, NICHE_WORDS_AT_LEAST)
    if popularity == "popular":
        return min(slider, POPULAR_WORDS_AT_MOST)
    return slider


NO_USER_MESSAGE = "We couldn't find that ListenBrainz username. Check the spelling."
NO_USER_STATS_MESSAGE = (
    "ListenBrainz hasn't worked out that user's listening stats yet. "
    "Try again later, or name some artists you like."
)
NO_SONGS_MATCHED_MESSAGE = (
    "We couldn't match any of those songs. "
    "Write each one as “Artist - Title”, one per line."
)


def empty_message(
    why_empty: str | None, had_artists: bool, had_songs: bool = False
) -> str:
    # Only when the username was the only way in (see Playlist.why_empty).
    if why_empty == "no_user":
        return NO_USER_MESSAGE
    if why_empty == "no_user_stats":
        return NO_USER_STATS_MESSAGE
    if not had_artists:
        # Pasted songs were given but none of them matched.
        if had_songs and why_empty == "no_seeds":
            return NO_SONGS_MATCHED_MESSAGE
        # Without artists, the engine finds songs by genre instead.
        if why_empty == "no_genre_match":
            return GENRES_ONLY_MESSAGE
        return NO_ARTISTS_MESSAGE
    return EMPTY_MESSAGES.get(why_empty, FALLBACK_MESSAGE)


def check_ready_to_build(http_request: Request) -> None:
    """The checks before any build: the server's ListenBrainz token, then the
    per-IP rate limit (#94). Making and refining a playlist both count."""
    # Without a token every ListenBrainz call fails and the engine returns
    # no tracks, which would look like "artists not found". Fail loudly instead.
    if not settings.listenbrainz_token:
        logger.error("LISTENBRAINZ_TOKEN is not set in server/.env")
        raise HTTPException(503, "The server is missing its ListenBrainz token.")

    # Counted here, after the input is checked, so a mistyped form doesn't
    # use up a build. Builds that find nothing still count: they cost the same.
    wait = playlist_limiter.check(client_ip(http_request), settings.playlists_per_hour)
    if wait is not None:
        minutes = math.ceil(wait / 60)
        raise HTTPException(
            429,
            "You've made a lot of playlists in the last hour. "
            f"Try again in {minutes} minute{'' if minutes == 1 else 's'}.",
            headers={"Retry-After": str(math.ceil(wait))},
        )


def check_gemini_key() -> None:
    if not settings.gemini_api_key:
        logger.error("GEMINI_API_KEY is not set in server/.env")
        raise HTTPException(503, "The server is missing its Gemini key.")


def split_seeds(seeds: list[str]) -> tuple[list[str], list[str]]:
    """The first MAX_SEEDS artists, and the ones that didn't fit."""
    return seeds[:MAX_SEEDS], seeds[MAX_SEEDS:]


def left_out_note(left_out: list[str]) -> list[str]:
    if not left_out:
        return []
    return [f"more than {MAX_SEEDS} artists (left out {', '.join(left_out)})"]


def years_note(year_min: int | None, year_max: int | None) -> list[str]:
    """A note for unsupported when the request named years.

    The engine doesn't filter by release year yet, so "80s synth stuff"
    would otherwise be quietly ignored. The years are still saved in
    parsed_request. Remove this once the engine uses year_min and year_max.
    """
    if year_min is None and year_max is None:
        return []
    if year_min is not None and year_max is not None:
        if year_min == year_max:
            years = f"{year_min}"
        elif year_min % 10 == 0 and year_max == year_min + 9:
            years = f"the {year_min}s"
        else:
            years = f"{year_min} to {year_max}"
    elif year_min is not None:
        years = f"{year_min} on"
    else:
        years = f"{year_max} or earlier"
    return [f"songs from {years}"]


# A refined playlist with at least this share of the original's songs
# counts as unchanged. The engine has no idea of energy or tempo, so a
# change like "more upbeat" can give the same list back.
UNCHANGED_SHARE = 0.8


def build_and_save(
    db: Session,
    body: PlaylistRequest,
    parsed: ParsedRequest,
    *,
    unsupported: list[str],
    parse_failed: bool,
    saved_request: dict,
    skip_songs: frozenset[str] | set[str] = frozenset(),
    refining: tuple[str, set[str]] | None = None,
) -> PlaylistResponse:
    """Build a playlist from the request, explain and save it, and answer.

    skip_songs are recording MBIDs to leave out, like songs the user
    thumbed down on the playlist they're refining. refining is the change
    and the original's songs, to say so when the change made no difference.
    """
    songs = song_lines(body.songs)
    playlist = build_playlist(
        parsed,
        niche=niche_for(body.niche, parsed.popularity),
        username=body.listenbrainz_username or None,
        new_to_me=body.new_to_me,
        songs=songs or None,
    )
    tracks = [t for t in playlist.tracks if t.recording_mbid not in skip_songs]

    if not tracks:
        raise HTTPException(
            422,
            empty_message(
                playlist.why_empty, bool(parsed.seed_artists), had_songs=bool(songs)
            ),
        )

    unsupported = [*unsupported, *years_note(parsed.year_min, parsed.year_max)]

    if refining:
        change, original_songs = refining
        repeated = sum(track.recording_mbid in original_songs for track in tracks)
        if repeated >= UNCHANGED_SHARE * len(tracks):
            unsupported = [*unsupported, f"“{change}” (it didn't change the songs)"]

    # The line under each song, from the facts behind its pick (#55).
    for track in tracks:
        track.reason = explain(track, mood=parsed.mood)

    saved = SavedPlaylist(
        tracks=[track.model_dump() for track in tracks],
        request=saved_request,
        parsed_request=parsed.model_dump(),
        # For "Made from" on shared pages: the artists or genres the engine used.
        made_from=playlist.made_from,
    )
    db.add(saved)
    db.commit()

    return PlaylistResponse(
        id=saved.id,
        tracks=tracks,
        unsupported=unsupported,
        parse_failed=parse_failed,
    )


# A plain def, not async def: a build waits on the network for several
# seconds, and FastAPI runs plain defs in a separate thread so the rest of
# the server keeps answering in the meantime.
@router.post("/playlist")
def create_playlist(
    body: PlaylistRequest,
    http_request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> PlaylistResponse:
    check_ready_to_build(http_request)

    parsed = ParsedRequest()
    parse_failed = False
    if body.request:
        check_gemini_key()
        result = parse_request(body.request, artists=body.artists)
        if result is None:
            if not body.artists:
                raise HTTPException(
                    503,
                    "We couldn't read your request right now. "
                    "Try again, or name an artist you like.",
                )
            parse_failed = True
        else:
            parsed = result

    parsed.seed_artists, left_out = merge_artists(body.artists, parsed.seed_artists)

    return build_and_save(
        db,
        body,
        parsed,
        unsupported=list(parsed.unsupported) + left_out_note(left_out),
        parse_failed=parse_failed,
        saved_request=body.model_dump(),
    )


# A saved playlist's share code (see SavedPlaylist.id).
PlaylistId = Annotated[str, Path(min_length=1, max_length=64)]
# A follow-up change, in the user's own words: spaces trimmed, never blank.
RefineText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
]


class RefineRequest(BaseModel):
    # "more upbeat, no pop", "more niche", "like Bonobo instead"
    request: RefineText


TOO_OLD_MESSAGE = "This playlist is too old to change. Make a new one instead."


@router.post("/playlists/{playlist_id}/refine")
def refine_playlist(
    playlist_id: PlaylistId,
    body: RefineRequest,
    http_request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> PlaylistResponse:
    """Make a new playlist from a saved one plus a change ("more upbeat").

    Gemini reads the original request and every change so far, oldest
    first. Whatever the changes don't mention stays: the artists, username,
    pasted songs and sliders. The result is a new playlist with its own id,
    so the original and its share link never change. Songs thumbed down on
    the original are left out.
    """
    original = db.get(SavedPlaylist, playlist_id)
    if original is None:
        raise HTTPException(404, "We couldn't find that playlist.")
    stored = original.request or {}
    try:
        first = PlaylistRequest.model_validate(
            {k: v for k, v in stored.items() if k in PlaylistRequest.model_fields}
        )
    except ValidationError:
        # Saved before requests were stored (or in an older shape).
        raise HTTPException(422, TOO_OLD_MESSAGE) from None

    check_ready_to_build(http_request)
    check_gemini_key()

    changes = [*stored.get("refinements", []), body.request]
    parsed = parse_request(first.request, artists=first.artists, changes=changes)
    if parsed is None:
        raise HTTPException(503, "We couldn't read that change right now. Try again.")

    # Gemini keeps the typed artists unless a change replaces them, so its
    # list is the whole list here (unlike a first build, where typed come first).
    parsed.seed_artists, left_out = split_seeds(parsed.seed_artists)

    thumbed_down = set(
        db.scalars(
            select(Rating.recording_mbid).where(
                Rating.playlist_id == playlist_id, Rating.thumbs_up.is_(False)
            )
        )
    )

    return build_and_save(
        db,
        first,
        parsed,
        unsupported=list(parsed.unsupported) + left_out_note(left_out),
        parse_failed=False,
        saved_request={
            **first.model_dump(),
            "refinements": changes,
            "refined_from": playlist_id,
        },
        skip_songs=thumbed_down,
        refining=(
            body.request,
            {track["recording_mbid"] for track in original.tracks},
        ),
    )
