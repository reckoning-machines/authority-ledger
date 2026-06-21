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


def test_explain_returns_none_for_unknown_boundary():
    ledger = AuthorityLedger(make_engine())

    assert ledger.explain("missing:boundary") is None


def test_explain_returns_five_answers_for_single_transfer():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    transfer = ledger.transfer(
        "portfolio:1:decision",
        "user",
        "alice",
        "assigned_owner",
        "initial_assignment",
    )

    explanation = ledger.explain("portfolio:1:decision")

    assert explanation == {
        "who": {"authority_type": "user", "authority_id": "alice"},
        "why_governs": "assigned_owner",
        "since_when": transfer.created_at,
        "previous": {"authority_type": None, "authority_id": None},
        "why_changed": "initial_assignment",
    }


def test_explain_uses_latest_transfer_for_multiple_transfers():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    ledger.transfer("portfolio:1:decision", "user", "alice", "assigned_owner", "initial")
    latest = ledger.transfer(
        "portfolio:1:decision",
        "committee",
        "risk",
        "committee_mandate",
        "handoff",
    )

    explanation = ledger.explain("portfolio:1:decision")

    assert explanation is not None
    assert explanation["who"] == {"authority_type": "committee", "authority_id": "risk"}
    assert explanation["since_when"] == latest.created_at


def test_explain_previous_authority_comes_from_latest_from_fields():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    ledger.transfer("portfolio:1:decision", "user", "alice", "assigned_owner", "initial")
    ledger.transfer("portfolio:1:decision", "team", "runtime", "runtime_owner", "handoff")

    explanation = ledger.explain("portfolio:1:decision")

    assert explanation is not None
    assert explanation["previous"] == {"authority_type": "user", "authority_id": "alice"}


def test_explain_reason_semantics_use_separate_reason_fields():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    ledger.transfer(
        "model:selection",
        "model",
        "risk_v4",
        "validated_model",
        "quarterly_refresh",
    )

    explanation = ledger.explain("model:selection")

    assert explanation is not None
    assert explanation["why_governs"] == "validated_model"
    assert explanation["why_changed"] == "quarterly_refresh"


def test_metadata_does_not_affect_any_explanation_answer():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    insert_transfer(
        engine,
        to_authority_type="user",
        to_authority_id="alice",
        assignment_reason_code="assigned_owner",
        transfer_reason_code="initial",
        metadata={
            "who": {"authority_type": "ignored", "authority_id": "ignored"},
            "why_governs": "ignored",
            "since_when": "2999-01-01",
            "previous": {"authority_type": "ignored", "authority_id": "ignored"},
            "why_changed": "ignored",
        },
        created_at=created_at,
    )

    stored_created_at = rows(engine)[0]["created_at"]
    explanation = ledger.explain("portfolio:1:decision")

    assert explanation == {
        "who": {"authority_type": "user", "authority_id": "alice"},
        "why_governs": "assigned_owner",
        "since_when": stored_created_at,
        "previous": {"authority_type": None, "authority_id": None},
        "why_changed": "initial",
    }


def test_explain_read_path_does_not_modify_rows():
    engine = make_engine()
    ledger = AuthorityLedger(engine)
    ledger.transfer("portfolio:1:decision", "user", "alice", "assigned_owner", "initial")
    before = rows(engine)

    ledger.explain("portfolio:1:decision")

    assert rows(engine) == before
