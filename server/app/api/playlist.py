import logging
import math
from typing import Annotated, Self

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import (
    BaseModel,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from sqlalchemy.orm import Session

from app.ai.explain import explain
from app.ai.parser import parse_request
from app.ai.schemas import ParsedRequest
from app.api.rate_limit import client_ip, playlist_limiter
from app.config import settings
from app.db import get_db
from app.engine.playlist import build_playlist
from app.engine.schemas import Track
from app.models import SavedPlaylist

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


# A plain def, not async def: a build waits on the network for several
# seconds, and FastAPI runs plain defs in a separate thread so the rest of
# the server keeps answering in the meantime.
@router.post("/playlist")
def create_playlist(
    body: PlaylistRequest,
    http_request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> PlaylistResponse:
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

    parsed = ParsedRequest()
    parse_failed = False
    if body.request:
        if not settings.gemini_api_key:
            logger.error("GEMINI_API_KEY is not set in server/.env")
            raise HTTPException(503, "The server is missing its Gemini key.")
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
    unsupported = list(parsed.unsupported)
    if left_out:
        unsupported.append(
            f"more than {MAX_SEEDS} artists (left out {', '.join(left_out)})"
        )

    songs = song_lines(body.songs)
    playlist = build_playlist(
        parsed,
        niche=niche_for(body.niche, parsed.popularity),
        username=body.listenbrainz_username or None,
        new_to_me=body.new_to_me,
        songs=songs or None,
    )

    if not playlist.tracks:
        raise HTTPException(
            422,
            empty_message(
                playlist.why_empty, bool(parsed.seed_artists), had_songs=bool(songs)
            ),
        )

    # The line under each song, from the facts behind its pick (#55).
    for track in playlist.tracks:
        track.reason = explain(track, mood=parsed.mood)

    saved = SavedPlaylist(
        tracks=playlist.model_dump()["tracks"],
        request=body.model_dump(),
        parsed_request=parsed.model_dump(),
        # For "Made from" on shared pages: the artists or genres the engine used.
        made_from=playlist.made_from,
    )
    db.add(saved)
    db.commit()

    return PlaylistResponse(
        id=saved.id,
        tracks=playlist.tracks,
        unsupported=unsupported,
        parse_failed=parse_failed,
    )
