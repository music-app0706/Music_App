"""The database tables.

After changing anything here, make a migration so everyone's database
updates too (see server/alembic/README).
"""

import secrets
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def make_share_code() -> str:
    """Make a random 11-character code, like "x7Kq2m3Lp9A".

    It's used as the playlist id and in share links. It's random so nobody
    can guess someone else's link by changing a number in the URL.
    """
    return secrets.token_urlsafe(8)


class SavedPlaylist(Base):
    """A playlist the app made and saved. Share links load it by its id.

    It's called SavedPlaylist so it doesn't clash with Playlist in
    app/engine/schemas.py, which is the playlist the engine sends back.
    """

    __tablename__ = "playlists"

    # A random code, made automatically when the playlist is saved.
    # Also used in the share link, like /p/x7Kq2m3Lp9A.
    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=make_share_code
    )

    # The list of tracks, saved as JSON. Each track has recording_mbid,
    # recording_name, artist_mbid, artist_name, release_name (optional),
    # caa_release_mbid (optional) and reason.
    tracks: Mapped[list[dict]] = mapped_column(JSONB)

    # What the user sent: the request text, slider values and taste input.
    # Refining a playlist ("more 90s") needs this to make it again.
    request: Mapped[dict | None] = mapped_column(JSONB)

    # What Gemini understood from the request. Empty (None) when Gemini
    # couldn't understand it and the user picked mood buttons instead.
    parsed_request: Mapped[dict | None] = mapped_column(JSONB)

    # What the playlist was made from, for "Made from" on shared pages: the
    # artists the engine found (so no typos), or the genres when no artists
    # were named. Empty (None) for playlists saved before this was added.
    made_from: Mapped[list[str] | None] = mapped_column(JSONB)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Rating(Base):
    """A thumbs up or down on one track in one playlist."""

    __tablename__ = "ratings"
    # One rating per track per playlist. Rating it again changes the rating.
    __table_args__ = (UniqueConstraint("playlist_id", "recording_mbid"),)

    # A random ID, made automatically when the rating is saved.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)

    # Deleting a playlist deletes its ratings too.
    playlist_id: Mapped[str] = mapped_column(
        ForeignKey("playlists.id", ondelete="CASCADE"), index=True
    )
    recording_mbid: Mapped[str] = mapped_column(String(36))

    # True for thumbs up, False for thumbs down.
    thumbs_up: Mapped[bool]

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
