from __future__ import annotations

import sqlalchemy as sa

metadata = sa.MetaData()

authority_transfer = sa.Table(
    "authority_transfer",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("boundary_name", sa.Text, nullable=False),
    sa.Column("from_authority_type", sa.Text, nullable=True),
    sa.Column("from_authority_id", sa.Text, nullable=True),
    sa.Column("to_authority_type", sa.Text, nullable=False),
    sa.Column("to_authority_id", sa.Text, nullable=False),
    sa.Column("assignment_reason_code", sa.Text, nullable=False),
    sa.Column("transfer_reason_code", sa.Text, nullable=False),
    sa.Column("metadata", sa.JSON, nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "(from_authority_type IS NULL AND from_authority_id IS NULL) OR "
        "(from_authority_type IS NOT NULL AND from_authority_id IS NOT NULL)",
        name="ck_authority_transfer_from_authority_pair_nullity",
    ),
    sa.Index(
        "ix_authority_transfer_boundary_created_id",
        "boundary_name",
        "created_at",
        "id",
    ),
)

__all__ = ["authority_transfer", "metadata"]
