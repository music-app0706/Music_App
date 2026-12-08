"""Share links and thumbs up/down for saved playlists.

GET    /playlists/{id}                          load a saved playlist (share links)
PUT    /playlists/{id}/ratings/{recording_mbid} thumbs up or down on one song
DELETE /playlists/{id}/ratings/{recording_mbid} take the thumbs back
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db import get_db
from app.engine.schemas import Track
from app.models import Rating, SavedPlaylist

router = APIRouter()

# Share codes are 11 characters today. The column allows up to 64.
PlaylistId = Annotated[str, Path(min_length=1, max_length=64)]
# MusicBrainz ids are 36 characters, like "e66b1022-d2d4-4d92-8916-72970de6426e".
RecordingMbid = Annotated[str, Path(min_length=36, max_length=36)]


class SavedPlaylistResponse(BaseModel):
    id: str
    tracks: list[Track]
    created_at: datetime
    # What the playlist was made from, so a shared page can say so: the
    # artists the engine found, or the genres when no artists were named.
    made_from: list[str]
    # The mood text as typed.
    request: str
    # Changes asked for after seeing the playlist, oldest first ("more
    # upbeat"), for a playlist made with POST /playlists/{id}/refine.
    refinements: list[str]
    # Thumbs so far: recording_mbid -> true (up) or false (down).
    # Songs with no rating aren't listed.
    ratings: dict[str, bool]


class RatingBody(BaseModel):
    thumbs_up: bool


class RatingResponse(BaseModel):
    recording_mbid: str
    thumbs_up: bool


def get_playlist_or_404(db: Session, playlist_id: str) -> SavedPlaylist:
    playlist = db.get(SavedPlaylist, playlist_id)
    if playlist is None:
        raise HTTPException(404, "We couldn't find that playlist.")
    return playlist


@router.get("/playlists/{playlist_id}")
def get_saved_playlist(
    playlist_id: PlaylistId, db: Annotated[Session, Depends(get_db)]
) -> SavedPlaylistResponse:
    playlist = get_playlist_or_404(db, playlist_id)
    ratings = db.scalars(select(Rating).where(Rating.playlist_id == playlist_id))
    # Older playlists may not have these saved, so fall back to empty.
    request = playlist.request or {}
    parsed = playlist.parsed_request or {}
    # Best first: what the engine says it was made from. Playlists saved
    # before that column existed fall back to the artists sent to the engine,
    # then to the artists as typed.
    made_from = (
        playlist.made_from or parsed.get("seed_artists") or request.get("artists", [])
    )
    return SavedPlaylistResponse(
        id=playlist.id,
        tracks=playlist.tracks,
        created_at=playlist.created_at,
        made_from=made_from,
        request=request.get("request", ""),
        refinements=request.get("refinements", []),
        ratings={rating.recording_mbid: rating.thumbs_up for rating in ratings},
    )


@router.put("/playlists/{playlist_id}/ratings/{recording_mbid}")
def rate_track(
    playlist_id: PlaylistId,
    recording_mbid: RecordingMbid,
    body: RatingBody,
    db: Annotated[Session, Depends(get_db)],
) -> RatingResponse:
    playlist = get_playlist_or_404(db, playlist_id)
    if not any(track["recording_mbid"] == recording_mbid for track in playlist.tracks):
        raise HTTPException(404, "That song isn't in this playlist.")

    # One rating per song per playlist. Rating it again changes the rating
    # instead of failing on the unique rule (an "upsert").
    upsert = (
        insert(Rating)
        .values(playlist_id=playlist_id, recording_mbid=recording_mbid, thumbs_up=body.thumbs_up)
        .on_conflict_do_update(
            index_elements=["playlist_id", "recording_mbid"],
            set_={"thumbs_up": body.thumbs_up},
        )
    )
    db.execute(upsert)
    db.commit()
    return RatingResponse(recording_mbid=recording_mbid, thumbs_up=body.thumbs_up)


@router.delete("/playlists/{playlist_id}/ratings/{recording_mbid}", status_code=204)
def unrate_track(
    playlist_id: PlaylistId,
    recording_mbid: RecordingMbid,
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    get_playlist_or_404(db, playlist_id)
    # Deleting a rating that isn't there is fine: the result is the same.
    db.execute(
        delete(Rating).where(
            Rating.playlist_id == playlist_id, Rating.recording_mbid == recording_mbid
        )
    )
    db.commit()
    return Response(status_code=204)
