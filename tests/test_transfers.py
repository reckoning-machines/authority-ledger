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
    from_authority_type=None,
    from_authority_id=None,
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
                from_authority_type=from_authority_type,
                from_authority_id=from_authority_id,
                to_authority_type=to_authority_type,
                to_authority_id=to_authority_id,
                assignment_reason_code=assignment_reason_code,
                transfer_reason_code=transfer_reason_code,
                metadata=metadata,
                created_at=created_at or datetime.now(timezone.utc),
            )
        )
        return int(result.inserted_primary_key[0])


def test_transfers_returns_empty_list_for_unknown_boundary():
    ledger = AuthorityLedger(make_engine())

    assert ledger.transfers("missing:boundary") == []


def test_transfers_returns_single_raw_transfer_row():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    inserted = ledger.transfer(
        "portfolio:1:decision",
        "user",
        "alice",
        "assigned_owner",
        "initial_assignment",
        metadata={"note": "payload"},
    )

    results = ledger.transfers("portfolio:1:decision")

    assert results == [inserted]
    assert results[0].from_authority_type is None
    assert results[0].from_authority_id is None
    assert results[0].to_authority_type == "user"
    assert results[0].to_authority_id == "alice"
    assert results[0].metadata == {"note": "payload"}


def test_transfers_returns_all_rows_for_boundary():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    first = ledger.transfer("portfolio:1:decision", "user", "alice", "assigned_owner", "initial")
    second = ledger.transfer("portfolio:1:decision", "team", "risk", "team_owner", "handoff")
    ledger.transfer("other:boundary", "user", "ignored", "owner", "initial")

    results = ledger.transfers("portfolio:1:decision")

    assert [row.id for row in results] == [first.id, second.id]
    assert [row.to_authority_id for row in results] == ["alice", "risk"]


def test_transfers_uses_created_at_asc_ordering():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    insert_transfer(
        engine,
        to_authority_id="newer",
        created_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
    )
    insert_transfer(
        engine,
        to_authority_id="older",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )

    results = ledger.transfers("portfolio:1:decision")

    assert [row.to_authority_id for row in results] == ["older", "newer"]


def test_transfers_uses_id_asc_tie_breaker():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    same_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
    first_id = insert_transfer(engine, to_authority_id="first-id", created_at=same_time)
    second_id = insert_transfer(engine, to_authority_id="second-id", created_at=same_time)

    results = ledger.transfers("portfolio:1:decision")

    assert first_id < second_id
    assert [row.to_authority_id for row in results] == ["first-id", "second-id"]


def test_transfers_preserves_assignment_and_transfer_reasons():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    ledger.transfer(
        "portfolio:1:decision",
        "committee",
        "risk",
        "committee_mandate",
        "owner_handoff",
    )

    result = ledger.transfers("portfolio:1:decision")[0]

    assert result.assignment_reason_code == "committee_mandate"
    assert result.transfer_reason_code == "owner_handoff"


def test_metadata_is_returned_as_payload_and_does_not_affect_ordering_or_identity():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    insert_transfer(
        engine,
        to_authority_type="user",
        to_authority_id="first",
        metadata={"created_at": "2999-01-01", "to_authority_id": "ignored"},
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    insert_transfer(
        engine,
        to_authority_type="team",
        to_authority_id="second",
        metadata={"created_at": "2000-01-01"},
        created_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
    )

    results = ledger.transfers("portfolio:1:decision")

    assert [row.to_authority_id for row in results] == ["first", "second"]
    assert results[0].to_authority_type == "user"
    assert results[0].metadata == {"created_at": "2999-01-01", "to_authority_id": "ignored"}


def test_transfers_read_path_does_not_modify_rows():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    ledger.transfer("portfolio:1:decision", "user", "alice", "assigned_owner", "initial")
    before = rows(engine)

    ledger.transfers("portfolio:1:decision")

    assert rows(engine) == before
