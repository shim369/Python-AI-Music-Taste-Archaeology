"""Songs on the record of each day

Revision ID: 3f0c5a7d9e21
Revises: b1efacd621d0
Create Date: 2026-12-29 01:55:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3f0c5a7d9e21"
down_revision: str | Sequence[str] | None = "b1efacd621d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "daily_tracks",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("position", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("track_id", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=300), nullable=False),
        sa.Column("answered_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint("position >= 0", name=op.f("ck_daily_tracks_position_non_negative")),
        sa.ForeignKeyConstraint(
            ["track_id"],
            ["tracks.id"],
            name=op.f("fk_daily_tracks_track_id_tracks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("day", "position", name=op.f("pk_daily_tracks")),
        sa.UniqueConstraint("day", "track_id", name=op.f("uq_daily_tracks_day_track_id")),
    )
    with op.batch_alter_table("daily_tracks", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_daily_tracks_track_id"), ["track_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("daily_tracks", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_daily_tracks_track_id"))

    op.drop_table("daily_tracks")
