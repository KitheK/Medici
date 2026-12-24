"""The numbered migrations build the same database the app builds, on an empty database.

Postgres files are checked against their SQLite partners here. They are run on a real Postgres
server in tests/security/test_postgres_migrations.py.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime

import pytest

from medici.listings.store import init_listings
from medici.network.verify import init_checks
from medici.refresh.run import needs_refresh
from medici.sources.boards.schedule import BoardSchedule
from medici.store import migrate
from medici.store.db import connect, init_schema

NOW = datetime(2026, 12, 23, tzinfo=UTC)


def _app_schema() -> sqlite3.Connection:
    """Every table the app creates today, each by its own owner's code."""
    conn = connect(":memory:")
    init_schema(conn)
    init_listings(conn)
    init_checks(conn)
    needs_refresh(conn, NOW)
    BoardSchedule(conn)
    return conn


def _tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    return {name for (name,) in rows if not name.startswith("sqlite_")} - {"schema_migrations"}


def _shape(conn: sqlite3.Connection, table: str) -> dict[str, object]:
    return {
        "columns": [tuple(row) for row in conn.execute(f"PRAGMA table_info({table})")],
        "foreign_keys": sorted(
            tuple(row)[2:] for row in conn.execute(f"PRAGMA foreign_key_list({table})")
        ),
        "indexes": sorted((row[1], row[2]) for row in conn.execute(f"PRAGMA index_list({table})")),
    }


@pytest.fixture
def migrated() -> sqlite3.Connection:
    conn = connect(":memory:")
    migrate.apply(conn, dialect="sqlite")
    yield conn
    conn.close()


def test_migrations_run_on_an_empty_database(migrated):
    assert migrate.applied_versions(migrated) == [m.version for m in migrate.discover("sqlite")]
    assert migrate.applied_versions(migrated)  # there is at least one


def test_migrations_build_every_table_the_app_builds(migrated):
    app = _app_schema()
    assert _tables(migrated) == _tables(app)
    for table in sorted(_tables(app)):
        assert _shape(migrated, table) == _shape(app, table), table


def test_running_again_changes_nothing(migrated):
    before = migrate.applied_versions(migrated)
    assert migrate.apply(migrated, dialect="sqlite") == []
    assert migrate.applied_versions(migrated) == before


def test_the_app_can_use_a_migrated_database(migrated):
    init_schema(migrated)  # the app's own start-up must accept what the migrations built
    init_listings(migrated)
    assert needs_refresh(migrated, NOW)


def test_a_failing_migration_leaves_nothing_behind(tmp_path):
    (tmp_path / "0001_good.sqlite.sql").write_text("CREATE TABLE a (x TEXT);\n", encoding="utf-8")
    (tmp_path / "0002_bad.sqlite.sql").write_text(
        "CREATE TABLE b (x TEXT);\nINSERT INTO missing VALUES (1);\n", encoding="utf-8"
    )
    conn = connect(":memory:")
    with pytest.raises(sqlite3.OperationalError):
        migrate.apply(conn, dialect="sqlite", directory=tmp_path)
    assert migrate.applied_versions(conn) == [1]
    assert _tables(conn) == {"a"}


def test_versions_are_numbered_without_gaps():
    for dialect in migrate.DIALECTS:
        versions = [m.version for m in migrate.discover(dialect)]
        assert versions == list(range(1, len(versions) + 1)), dialect


def test_every_migration_has_a_partner_for_each_database():
    names = {d: [(m.version, m.name) for m in migrate.discover(d)] for d in migrate.DIALECTS}
    assert names["sqlite"] == names["postgres"]


def test_a_stray_file_in_migrations_is_refused(tmp_path):
    (tmp_path / "1_create.sql").write_text("CREATE TABLE a (x TEXT);\n", encoding="utf-8")
    with pytest.raises(ValueError, match="1_create.sql"):
        migrate.discover("sqlite", directory=tmp_path)


def test_a_missing_or_empty_migrations_folder_is_an_error(tmp_path):
    """An install without `migrations/` must not look like a database with nothing to do."""
    with pytest.raises(FileNotFoundError, match="migrations"):
        migrate.apply(connect(":memory:"), dialect="sqlite", directory=tmp_path / "missing")
    (tmp_path / "0001_only.postgres.sql").write_text("CREATE TABLE a (x TEXT);\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no sqlite migrations"):
        migrate.apply(connect(":memory:"), dialect="sqlite", directory=tmp_path)


def test_postgres_runner_uses_its_own_files_and_placeholders():
    executed: list[tuple[str, tuple]] = []

    class FakeCursor:
        def execute(self, sql, params=()):
            executed.append((" ".join(sql.split()), tuple(params)))

        def fetchall(self):
            return []

    class FakePostgres:
        def cursor(self):
            return FakeCursor()

        def commit(self):
            executed.append(("COMMIT", ()))

        def rollback(self):  # pragma: no cover - only on failure
            executed.append(("ROLLBACK", ()))

    applied = migrate.apply(FakePostgres(), dialect="postgres")
    assert applied == [m.version for m in migrate.discover("postgres")]
    sql = [statement for statement, _ in executed]
    assert any("GENERATED BY DEFAULT AS IDENTITY" in s for s in sql)
    assert not any("AUTOINCREMENT" in s or "PRAGMA" in s for s in sql)
    records = [(s, p) for s, p in executed if s.startswith("INSERT INTO schema_migrations")]
    assert records and all("%s" in s and "?" not in s for s, _ in records)


_CREATE = re.compile(r"CREATE TABLE IF NOT EXISTS (\w+) \((.*?)\n\);", re.S)


def _columns(sql: str) -> dict[str, list[tuple[str, bool]]]:
    """Table → [(column, not null)] from the CREATE TABLE statements of one file."""
    tables = {}
    for table, body in _CREATE.findall(sql):
        columns = []
        for line in body.splitlines():
            line = line.strip().rstrip(",")
            if not line or line.startswith(("PRIMARY KEY", "--")):
                continue
            name = line.split()[0]
            not_null = "NOT NULL" in line or "PRIMARY KEY" in line
            columns.append((name, not_null))
        tables[table] = columns
    return tables


def test_postgres_files_define_the_same_tables_and_columns():
    sqlite_files = migrate.discover("sqlite")
    postgres_files = migrate.discover("postgres")
    for lite, pg in zip(sqlite_files, postgres_files, strict=True):
        assert _columns(pg.sql) == _columns(lite.sql), pg.path.name


def test_postgres_files_use_no_sqlite_only_syntax():
    banned = ("AUTOINCREMENT", "PRAGMA", "INSERT OR", "WITHOUT ROWID", "BEGIN IMMEDIATE")
    for m in migrate.discover("postgres"):
        found = [word for word in banned if word in m.sql.upper()]
        assert found == [], m.path.name


def test_migrations_hold_no_data_or_secrets():
    """Schema only: no rows, and nothing that looks like a key, address or password."""
    for dialect in migrate.DIALECTS:
        for m in migrate.discover(dialect):
            upper = m.sql.upper()
            assert "INSERT " not in upper and "COPY " not in upper, m.path.name
            assert "@" not in m.sql, m.path.name
            assert not re.search(r"password|secret|api[_-]?key|token", m.sql, re.I), m.path.name
