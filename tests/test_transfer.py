import pytest
import sqlalchemy as sa

from authority_ledger import AuthorityLedger
from authority_ledger.schema import authority_transfer, metadata as schema_metadata


@pytest.fixture()
def engine():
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


def test_first_transfer_inserts_one_row_with_null_prior_authority(engine):
    ledger = AuthorityLedger(engine)

    result = ledger.transfer(
        "portfolio:1:decision",
        "user",
        "alice",
        "assigned_owner",
        "initial_assignment",
    )

    stored = rows(engine)
    assert len(stored) == 1
    assert result.id == stored[0]["id"]
    assert stored[0]["boundary_name"] == "portfolio:1:decision"
    assert stored[0]["from_authority_type"] is None
    assert stored[0]["from_authority_id"] is None
    assert stored[0]["to_authority_type"] == "user"
    assert stored[0]["to_authority_id"] == "alice"


def test_second_transfer_copies_previous_authority_into_from_fields(engine):
    ledger = AuthorityLedger(engine)
    ledger.transfer("portfolio:1:decision", "user", "alice", "assigned_owner", "initial_assignment")

    second = ledger.transfer(
        "portfolio:1:decision",
        "committee",
        "risk",
        "committee_mandate",
        "owner_handoff",
    )

    stored = rows(engine)
    assert len(stored) == 2
    assert second.from_authority_type == "user"
    assert second.from_authority_id == "alice"
    assert stored[1]["from_authority_type"] == "user"
    assert stored[1]["from_authority_id"] == "alice"
    assert stored[1]["to_authority_type"] == "committee"
    assert stored[1]["to_authority_id"] == "risk"


def test_assignment_and_transfer_reasons_are_stored_separately(engine):
    ledger = AuthorityLedger(engine)

    result = ledger.transfer(
        "model:selection",
        "model",
        "risk_v4",
        "validated_model",
        "quarterly_refresh",
    )

    assert result.assignment_reason_code == "validated_model"
    assert result.transfer_reason_code == "quarterly_refresh"
    assert result.assignment_reason_code != result.transfer_reason_code


def test_transfer_is_append_only_and_existing_rows_remain_unchanged(engine):
    ledger = AuthorityLedger(engine)
    first = ledger.transfer("repo:owner", "team", "platform", "code_owner", "initial_assignment")
    first_before = rows(engine)[0]

    ledger.transfer("repo:owner", "team", "runtime", "runtime_owner", "handoff")

    stored = rows(engine)
    assert len(stored) == 2
    assert stored[0] == first_before
    assert stored[0]["id"] == first.id


def test_failed_transfer_rolls_back_without_partial_row(engine):
    ledger = AuthorityLedger(engine)

    with pytest.raises(sa.exc.StatementError):
        ledger.transfer(
            "bad:metadata",
            "user",
            "alice",
            "assigned_owner",
            "initial_assignment",
            metadata={"not_json": object()},
        )

    assert rows(engine) == []


def test_metadata_is_stored_as_payload_and_does_not_affect_authority_fields(engine):
    ledger = AuthorityLedger(engine)

    result = ledger.transfer(
        "execution:run",
        "worker",
        "executor",
        "runtime_owner",
        "run_started",
        metadata={"note": "payload only", "authority_type": "ignored"},
    )

    assert result.metadata == {"note": "payload only", "authority_type": "ignored"}
    assert result.to_authority_type == "worker"
    assert result.to_authority_id == "executor"
    assert result.assignment_reason_code == "runtime_owner"
    assert result.transfer_reason_code == "run_started"
