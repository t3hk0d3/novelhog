"""Chapter contents keep the ids of their paragraphs, so a new download can carry them over.

`chapter_contents` gains `paragraph_ids` (NULL for existing content, whose ids are derived from
its text on read; see `novelhog.domain.paragraphs`). Additive only; downgrade drops the column.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "chapter_contents",
        sa.Column("paragraph_ids", sa.JSON().with_variant(JSONB, "postgresql")),
    )


def downgrade() -> None:
    with op.batch_alter_table("chapter_contents") as batch:
        batch.drop_column("paragraph_ids")
