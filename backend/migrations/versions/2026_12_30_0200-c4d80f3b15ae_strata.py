"""Named layers of taste

Revision ID: c4d80f3b15ae
Revises: 7a1e4c92b6d3
Create Date: 2026-12-30 02:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4d80f3b15ae"
down_revision: str | Sequence[str] | None = "7a1e4c92b6d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "strata",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("analysis_run_id", sa.Integer(), nullable=True),
        sa.Column("start_month", sa.String(length=7), nullable=False),
        sa.Column("end_month", sa.String(length=7), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("tag_ids", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["analysis_run_id"],
            ["analysis_runs.id"],
            name=op.f("fk_strata_analysis_run_id_analysis_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_strata")),
    )
    with op.batch_alter_table("strata", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_strata_analysis_run_id"), ["analysis_run_id"])


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("strata", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_strata_analysis_run_id"))

    op.drop_table("strata")
