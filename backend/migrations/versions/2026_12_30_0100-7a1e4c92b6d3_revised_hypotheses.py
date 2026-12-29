"""Which refuted hypothesis a new one was made from

Revision ID: 7a1e4c92b6d3
Revises: 3f0c5a7d9e21
Create Date: 2026-12-30 01:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7a1e4c92b6d3"
down_revision: str | Sequence[str] | None = "3f0c5a7d9e21"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("hypotheses", schema=None) as batch_op:
        batch_op.add_column(sa.Column("revised_from_id", sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f("ix_hypotheses_revised_from_id"), ["revised_from_id"])
        batch_op.create_foreign_key(
            batch_op.f("fk_hypotheses_revised_from_id_hypotheses"),
            "hypotheses",
            ["revised_from_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("hypotheses", schema=None) as batch_op:
        batch_op.drop_constraint(
            batch_op.f("fk_hypotheses_revised_from_id_hypotheses"), type_="foreignkey"
        )
        batch_op.drop_index(batch_op.f("ix_hypotheses_revised_from_id"))
        batch_op.drop_column("revised_from_id")
