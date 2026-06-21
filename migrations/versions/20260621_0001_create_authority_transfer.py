"""create authority_transfer

Revision ID: 20260621_0001
Revises:
Create Date: 2026-06-21
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20260621_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "authority_transfer",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("boundary_name", sa.Text(), nullable=False),
        sa.Column("from_authority_type", sa.Text(), nullable=True),
        sa.Column("from_authority_id", sa.Text(), nullable=True),
        sa.Column("to_authority_type", sa.Text(), nullable=False),
        sa.Column("to_authority_id", sa.Text(), nullable=False),
        sa.Column("assignment_reason_code", sa.Text(), nullable=False),
        sa.Column("transfer_reason_code", sa.Text(), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(from_authority_type IS NULL AND from_authority_id IS NULL) OR "
            "(from_authority_type IS NOT NULL AND from_authority_id IS NOT NULL)",
            name="ck_authority_transfer_from_authority_pair_nullity",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_authority_transfer_boundary_created_id",
        "authority_transfer",
        ["boundary_name", "created_at", "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_authority_transfer_boundary_created_id",
        table_name="authority_transfer",
    )
    op.drop_table("authority_transfer")
