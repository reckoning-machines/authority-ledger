from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from authority_ledger.schema import authority_transfer


@dataclass(frozen=True)
class TransferResult:
    id: int
    boundary_name: str
    from_authority_type: str | None
    from_authority_id: str | None
    to_authority_type: str
    to_authority_id: str
    assignment_reason_code: str
    transfer_reason_code: str
    metadata: dict[str, Any] | None
    created_at: datetime


@dataclass(frozen=True)
class CurrentResult:
    authority_type: str
    authority_id: str
    assignment_reason_code: str
    created_at: datetime


class AuthorityLedger:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def transfer(
        self,
        boundary: str,
        authority_type: str,
        authority_id: str,
        assignment_reason_code: str,
        transfer_reason_code: str,
        metadata: dict[str, Any] | None = None,
    ) -> TransferResult:
        created_at = datetime.now(timezone.utc)

        with self._engine.begin() as connection:
            latest = connection.execute(
                _latest_transfer_query(boundary).with_only_columns(
                    authority_transfer.c.to_authority_type,
                    authority_transfer.c.to_authority_id,
                )
            ).first()

            from_authority_type = latest.to_authority_type if latest is not None else None
            from_authority_id = latest.to_authority_id if latest is not None else None

            result = connection.execute(
                authority_transfer.insert().values(
                    boundary_name=boundary,
                    from_authority_type=from_authority_type,
                    from_authority_id=from_authority_id,
                    to_authority_type=authority_type,
                    to_authority_id=authority_id,
                    assignment_reason_code=assignment_reason_code,
                    transfer_reason_code=transfer_reason_code,
                    metadata=metadata,
                    created_at=created_at,
                )
            )
            inserted_id = int(result.inserted_primary_key[0])

            inserted = connection.execute(
                sa.select(authority_transfer).where(authority_transfer.c.id == inserted_id)
            ).one()

        return TransferResult(**dict(inserted._mapping))

    def current(self, boundary: str) -> CurrentResult | None:
        with self._engine.connect() as connection:
            row = connection.execute(
                _latest_transfer_query(boundary).with_only_columns(
                    authority_transfer.c.to_authority_type,
                    authority_transfer.c.to_authority_id,
                    authority_transfer.c.assignment_reason_code,
                    authority_transfer.c.created_at,
                )
            ).first()

        if row is None:
            return None

        return CurrentResult(
            authority_type=row.to_authority_type,
            authority_id=row.to_authority_id,
            assignment_reason_code=row.assignment_reason_code,
            created_at=row.created_at,
        )

    def transfers(self, boundary: str) -> list[TransferResult]:
        with self._engine.connect() as connection:
            rows = connection.execute(
                sa.select(authority_transfer)
                .where(authority_transfer.c.boundary_name == boundary)
                .order_by(
                    authority_transfer.c.created_at.asc(),
                    authority_transfer.c.id.asc(),
                )
            ).all()

        return [TransferResult(**dict(row._mapping)) for row in rows]


def _latest_transfer_query(boundary: str) -> sa.Select[tuple[Any, ...]]:
    return (
        sa.select(authority_transfer)
        .where(authority_transfer.c.boundary_name == boundary)
        .order_by(
            authority_transfer.c.created_at.desc(),
            authority_transfer.c.id.desc(),
        )
        .limit(1)
    )


__all__ = ["AuthorityLedger", "CurrentResult", "TransferResult"]
