import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
import sqlalchemy as sa

from authority_ledger.ledger import AuthorityLedger, _advisory_lock_key
from authority_ledger.schema import authority_transfer, metadata as schema_metadata


class FakeResult:
    def first(self):
        return None


class FakeConnection:
    def __init__(self):
        self.calls = []

    def execute(self, statement, parameters=None):
        text = str(statement)
        if "pg_advisory_xact_lock" in text:
            self.calls.append(("lock", parameters["lock_key"]))
        elif "authority_transfer" in text:
            self.calls.append(("latest-read", None))
        else:
            self.calls.append(("other", None))
        return FakeResult()


def test_postgresql_advisory_lock_sql_is_issued_before_latest_transfer_read():
    ledger = AuthorityLedger(object(), use_advisory_lock=True)
    connection = FakeConnection()

    ledger._prepare_transfer_transaction(connection, "portfolio:1:decision")

    assert [call[0] for call in connection.calls] == ["lock", "latest-read"]


def test_different_boundaries_do_not_share_advisory_lock_key():
    assert _advisory_lock_key("boundary:a") != _advisory_lock_key("boundary:b")


def test_sqlite_transfer_behavior_does_not_require_advisory_lock():
    engine = sa.create_engine("sqlite:///:memory:")
    schema_metadata.create_all(engine)
    ledger = AuthorityLedger(engine)

    ledger.transfer("portfolio:1:decision", "user", "alice", "owner", "initial")

    with engine.connect() as connection:
        rows = list(connection.execute(sa.select(authority_transfer)))

    assert len(rows) == 1


def postgres_engine_or_skip():
    url = os.environ.get("AUTHORITY_LEDGER_POSTGRES_URL")
    if not url:
        pytest.skip("AUTHORITY_LEDGER_POSTGRES_URL is not set; skipping PostgreSQL concurrency certification")
    try:
        engine = sa.create_engine(url)
        with engine.connect() as connection:
            connection.execute(sa.text("SELECT 1"))
    except Exception as exc:
        pytest.skip(f"PostgreSQL concurrency certification unavailable: {exc}")
    return engine


@pytest.mark.integration
def test_postgresql_same_boundary_concurrent_transfers_serialize():
    engine = postgres_engine_or_skip()
    schema_metadata.drop_all(engine)
    schema_metadata.create_all(engine)
    barrier = threading.Barrier(2)

    def do_transfer(authority_id):
        ledger = AuthorityLedger(engine, use_advisory_lock=True)
        barrier.wait(timeout=10)
        return ledger.transfer(
            "portfolio:1:decision",
            "user",
            authority_id,
            "owner",
            f"handoff_{authority_id}",
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(do_transfer, ["alice", "bob"]))

    transfers = AuthorityLedger(engine).transfers("portfolio:1:decision")

    assert len(results) == 2
    assert len(transfers) == 2
    assert transfers[0].from_authority_type is None
    assert transfers[0].from_authority_id is None
    assert transfers[1].from_authority_type == transfers[0].to_authority_type
    assert transfers[1].from_authority_id == transfers[0].to_authority_id


@pytest.mark.integration
def test_postgresql_failed_concurrent_transfer_inserts_no_partial_row():
    engine = postgres_engine_or_skip()
    schema_metadata.drop_all(engine)
    schema_metadata.create_all(engine)
    ledger = AuthorityLedger(engine, use_advisory_lock=True)

    with pytest.raises(sa.exc.StatementError):
        ledger.transfer(
            "portfolio:1:decision",
            "user",
            "alice",
            "owner",
            "initial",
            metadata={"not_json": object()},
        )

    assert ledger.transfers("portfolio:1:decision") == []


@pytest.mark.integration
def test_postgresql_different_boundary_transfers_can_use_different_lock_keys():
    assert _advisory_lock_key("portfolio:1:decision") != _advisory_lock_key("portfolio:2:decision")

    engine = postgres_engine_or_skip()
    schema_metadata.drop_all(engine)
    schema_metadata.create_all(engine)
    started = threading.Event()

    def slow_transfer():
        ledger = AuthorityLedger(engine, use_advisory_lock=True)
        with engine.begin() as connection:
            ledger._acquire_boundary_transfer_lock(connection, "portfolio:1:decision")
            started.set()
            time.sleep(0.5)

    def other_boundary_transfer():
        started.wait(timeout=10)
        return AuthorityLedger(engine, use_advisory_lock=True).transfer(
            "portfolio:2:decision",
            "user",
            "bob",
            "owner",
            "initial",
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        slow = executor.submit(slow_transfer)
        other = executor.submit(other_boundary_transfer)
        result = other.result(timeout=5)
        slow.result(timeout=5)

    assert result.boundary_name == "portfolio:2:decision"
