"""The database tables.

After changing anything here, make a migration so everyone's database
updates too (see server/alembic/README).
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Playlist(Base):
    """A playlist the app made. Share links load it by its id."""

    __tablename__ = "playlists"

    # Made by the playlist endpoint. Also used in the share link.
    id: Mapped[str] = mapped_column(String(64), primary_key=True)

    # The list of tracks, saved as JSON. Each track has recording_mbid,
    # recording_name, artist_mbid, artist_name, release_name (optional),
    # caa_release_mbid (optional) and reason.
    tracks: Mapped[list[dict]] = mapped_column(JSONB)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Rating(Base):
    """A thumbs up or down on one track in one playlist."""

    __tablename__ = "ratings"
    # One rating per track per playlist. Rating it again changes the rating.
    __table_args__ = (UniqueConstraint("playlist_id", "recording_mbid"),)

    id: Mapped[int] = mapped_column(primary_key=True)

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
