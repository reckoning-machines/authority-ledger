from pathlib import Path

import sqlalchemy as sa

from authority_ledger.schema import authority_transfer, metadata


REQUIRED_COLUMNS = {
    "id",
    "boundary_name",
    "from_authority_type",
    "from_authority_id",
    "to_authority_type",
    "to_authority_id",
    "assignment_reason_code",
    "transfer_reason_code",
    "metadata",
    "created_at",
}

EXCLUDED_TABLES = {
    "authority_boundary",
    "authority_entry",
    "authority_violation",
    "authority_policy",
    "authority_event",
    "authority_projection",
    "authority_state",
    "authority_diagnostic",
}

EXPECTED_NULLABILITY = {
    "id": False,
    "boundary_name": False,
    "from_authority_type": True,
    "from_authority_id": True,
    "to_authority_type": False,
    "to_authority_id": False,
    "assignment_reason_code": False,
    "transfer_reason_code": False,
    "metadata": True,
    "created_at": False,
}


def test_metadata_defines_exactly_authority_transfer_table():
    assert set(metadata.tables) == {"authority_transfer"}
    assert authority_transfer.name == "authority_transfer"


def test_sqlite_schema_contains_required_columns_and_no_excluded_tables():
    engine = sa.create_engine("sqlite:///:memory:")
    metadata.create_all(engine)

    inspector = sa.inspect(engine)
    table_names = set(inspector.get_table_names())

    assert "authority_transfer" in table_names
    assert table_names.isdisjoint(EXCLUDED_TABLES)

    columns = {column["name"]: column for column in inspector.get_columns("authority_transfer")}
    assert set(columns) == REQUIRED_COLUMNS


def test_sqlite_column_nullability_matches_contract():
    engine = sa.create_engine("sqlite:///:memory:")
    metadata.create_all(engine)

    inspector = sa.inspect(engine)
    columns = {column["name"]: column for column in inspector.get_columns("authority_transfer")}

    assert {name: columns[name]["nullable"] for name in REQUIRED_COLUMNS} == EXPECTED_NULLABILITY


def test_initial_migration_declares_only_authority_transfer_table():
    migration = Path("migrations/versions/20260621_0001_create_authority_transfer.py")
    text = migration.read_text()

    assert 'op.create_table(\n        "authority_transfer"' in text
    for table_name in EXCLUDED_TABLES:
        assert f'"{table_name}"' not in text
