import logging
from typing import Annotated, Self

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy.orm import Session

from app.ai.parser import parse_request
from app.ai.schemas import ParsedRequest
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


class PlaylistRequest(BaseModel):
    artists: list[ArtistName] = Field(default_factory=list, max_length=MAX_SEEDS)
    # The "What are you in the mood for?" box, in the user's own words.
    request: RequestText = ""
    # The "How niche?" slider: 0 is closest matches first, 1 is least popular first.
    niche: float = Field(default=0.5, ge=0, le=1)

    @model_validator(mode="after")
    def needs_artists_or_request(self) -> Self:
        if not self.artists and not self.request:
            raise ValueError("Name an artist or say what you're in the mood for.")
        return self


class PlaylistResponse(BaseModel):
    id: str
    tracks: list[Track]
    # Parts of the request we can't do yet ("instrumental only", "20 songs"),
    # so the page can tell the user.
    unsupported: list[str] = Field(default_factory=list)
    # True when the request text couldn't be read and only the artists were used.
    parse_failed: bool = False


def merge_artists(typed: list[str], found: list[str]) -> list[str]:
    """Typed artists first, then ones found in the text, without repeats."""
    merged: dict[str, str] = {}
    for name in typed + found:
        name = name.strip()
        if name:
            merged.setdefault(name.casefold(), name)
    return list(merged.values())[:MAX_SEEDS]


# A plain def, not async def: a build waits on the network for several
# seconds, and FastAPI runs plain defs in a separate thread so the rest of
# the server keeps answering in the meantime.
@router.post("/playlist")
def create_playlist(
    body: PlaylistRequest, db: Annotated[Session, Depends(get_db)]
) -> PlaylistResponse:
    # Without a token every ListenBrainz call fails and the engine returns
    # no tracks, which would look like "artists not found". Fail loudly instead.
    if not settings.listenbrainz_token:
        logger.error("LISTENBRAINZ_TOKEN is not set in server/.env")
        raise HTTPException(503, "The server is missing its ListenBrainz token.")

    parsed = ParsedRequest()
    parse_failed = False
    if body.request:
        if not settings.gemini_api_key:
            logger.error("GEMINI_API_KEY is not set in server/.env")
            raise HTTPException(503, "The server is missing its Gemini key.")
        result = parse_request(body.request)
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

    parsed.seed_artists = merge_artists(body.artists, parsed.seed_artists)
    playlist = build_playlist(parsed, niche=body.niche)

    if not playlist.tracks:
        if parsed.seed_artists:
            detail = "We couldn't find any of those artists. Check the spelling."
        else:
            detail = "We couldn't make a playlist from that yet. Try naming an artist you like."
        raise HTTPException(422, detail)

    saved = SavedPlaylist(
        tracks=playlist.model_dump()["tracks"],
        request=body.model_dump(),
        parsed_request=parsed.model_dump(),
    )
    db.add(saved)
    db.commit()

    return PlaylistResponse(
        id=saved.id,
        tracks=playlist.tracks,
        unsupported=parsed.unsupported,
        parse_failed=parse_failed,
    )
