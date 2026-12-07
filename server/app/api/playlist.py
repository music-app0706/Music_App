import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from app.ai.schemas import ParsedRequest
from app.config import settings
from app.db import get_db
from app.engine.playlist import build_playlist
from app.engine.schemas import Track
from app.models import SavedPlaylist

logger = logging.getLogger(__name__)

router = APIRouter()

# One artist name as typed: spaces trimmed, never blank.
ArtistName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class PlaylistRequest(BaseModel):
    artists: list[ArtistName] = Field(min_length=1, max_length=5)
    # The "How niche?" slider: 0 is closest matches first, 1 is least popular first.
    niche: float = Field(default=0.5, ge=0, le=1)


class PlaylistResponse(BaseModel):
    id: str
    tracks: list[Track]


# A plain def, not async def: a build waits on the network for about 30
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

    parsed = ParsedRequest(seed_artists=body.artists)
    playlist = build_playlist(parsed, niche=body.niche)

    if not playlist.tracks:
        raise HTTPException(
            422, "We couldn't find any of those artists. Check the spelling."
        )

    saved = SavedPlaylist(
        tracks=playlist.model_dump()["tracks"],
        request=body.model_dump(),
        parsed_request=parsed.model_dump(),
    )
    db.add(saved)
    db.commit()

    return PlaylistResponse(id=saved.id, tracks=playlist.tracks)
