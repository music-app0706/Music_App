"""Add made_from to playlists.

What a playlist was made from (the artists the engine found, or the
genres), for "Made from" on shared pages. Old playlists get an empty value.

Revision ID: 0b7f23a57869
Revises: 63400cb00986
Create Date: 2026-12-07 17:42:01.780879

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# Alembic uses these to put migrations in order. This one comes after the first.
revision: str = "0b7f23a57869"
down_revision: Union[str, Sequence[str], None] = "63400cb00986"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add the column."""
    op.add_column(
        "playlists",
        sa.Column("made_from", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    """Remove the column (undo upgrade)."""
    op.drop_column("playlists", "made_from")
