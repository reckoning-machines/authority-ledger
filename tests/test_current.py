from datetime import datetime, timezone

import sqlalchemy as sa

from authority_ledger import AuthorityLedger
from authority_ledger.schema import authority_transfer, metadata as schema_metadata


def make_engine():
    engine = sa.create_engine("sqlite:///:memory:")
    schema_metadata.create_all(engine)
    return engine


def rows(engine):
    with engine.connect() as connection:
        return [
            dict(row._mapping)
            for row in connection.execute(
                sa.select(authority_transfer).order_by(authority_transfer.c.id)
            )
        ]


def insert_transfer(
    engine,
    *,
    boundary_name="portfolio:1:decision",
    to_authority_type="user",
    to_authority_id="alice",
    assignment_reason_code="assigned_owner",
    transfer_reason_code="initial_assignment",
    metadata=None,
    created_at=None,
):
    with engine.begin() as connection:
        result = connection.execute(
            authority_transfer.insert().values(
                boundary_name=boundary_name,
                from_authority_type=None,
                from_authority_id=None,
                to_authority_type=to_authority_type,
                to_authority_id=to_authority_id,
                assignment_reason_code=assignment_reason_code,
                transfer_reason_code=transfer_reason_code,
                metadata=metadata,
                created_at=created_at or datetime.now(timezone.utc),
            )
        )
        return int(result.inserted_primary_key[0])


def test_current_returns_none_for_unknown_boundary():
    ledger = AuthorityLedger(make_engine())

    assert ledger.current("missing:boundary") is None


def test_current_returns_single_transfer_authority():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    transfer = ledger.transfer(
        "portfolio:1:decision",
        "user",
        "alice",
        "assigned_owner",
        "initial_assignment",
    )

    current = ledger.current("portfolio:1:decision")

    assert current is not None
    assert current.authority_type == "user"
    assert current.authority_id == "alice"
    assert current.assignment_reason_code == "assigned_owner"
    assert current.created_at == transfer.created_at


def test_current_returns_latest_transfer_authority():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    ledger.transfer("portfolio:1:decision", "user", "alice", "assigned_owner", "initial_assignment")
    ledger.transfer("portfolio:1:decision", "committee", "risk", "committee_mandate", "handoff")

    current = ledger.current("portfolio:1:decision")

    assert current is not None
    assert current.authority_type == "committee"
    assert current.authority_id == "risk"
    assert current.assignment_reason_code == "committee_mandate"


def test_current_uses_created_at_desc_ordering():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    insert_transfer(
        engine,
        to_authority_type="user",
        to_authority_id="older",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    insert_transfer(
        engine,
        to_authority_type="user",
        to_authority_id="newer",
        created_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
    )

    current = ledger.current("portfolio:1:decision")

    assert current is not None
    assert current.authority_id == "newer"


def test_current_uses_id_desc_tie_breaker():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    same_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
    older_id = insert_transfer(
        engine,
        to_authority_type="user",
        to_authority_id="older-id",
        created_at=same_time,
    )
    newer_id = insert_transfer(
        engine,
        to_authority_type="user",
        to_authority_id="newer-id",
        created_at=same_time,
    )

    current = ledger.current("portfolio:1:decision")

    assert newer_id > older_id
    assert current is not None
    assert current.authority_id == "newer-id"


def test_metadata_does_not_affect_current_selection_or_ordering():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    insert_transfer(
        engine,
        to_authority_type="user",
        to_authority_id="metadata-claims-newer",
        metadata={"created_at": "2999-01-01", "authority_id": "ignored"},
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    insert_transfer(
        engine,
        to_authority_type="user",
        to_authority_id="actual-newer",
        metadata={"created_at": "2000-01-01"},
        created_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
    )

    current = ledger.current("portfolio:1:decision")

    assert current is not None
    assert current.authority_id == "actual-newer"


def test_current_read_path_does_not_modify_existing_rows():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    ledger.transfer("portfolio:1:decision", "user", "alice", "assigned_owner", "initial_assignment")
    before = rows(engine)

    ledger.current("portfolio:1:decision")

    assert rows(engine) == before
