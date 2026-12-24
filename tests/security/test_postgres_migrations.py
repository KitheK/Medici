"""The Postgres migrations run on a real Postgres server and build what the SQLite ones build.

Needs the driver (`pip install -e ".[dev,postgres]"`) and a disposable server named by
`MEDICI_TEST_DATABASE_URL`, never a real database. Each run works in a schema of its own and drops
it afterwards. Without them the test is skipped, unless `MEDICI_REQUIRE_POSTGRES=1` (set in CI),
where it fails instead, so a missing service cannot pass quietly.
"""

from __future__ import annotations

import os
import secrets

import pytest

from medici.store import migrate, postgres
from medici.store.db import connect as sqlite_connect

try:
    import psycopg
    from psycopg import errors, sql
except ImportError:  # the optional extra is not installed: the fixture skips or fails
    psycopg = None

pytestmark = pytest.mark.integration

URL_ENV = "MEDICI_TEST_DATABASE_URL"
REQUIRE_ENV = "MEDICI_REQUIRE_POSTGRES"


def _unavailable(reason: str):
    if os.environ.get(REQUIRE_ENV) == "1":
        pytest.fail(f"{REQUIRE_ENV}=1 but {reason}")
    pytest.skip(reason)


@pytest.fixture
def pg():
    if psycopg is None:
        _unavailable("the psycopg driver is not installed")
    url = os.environ.get(URL_ENV)
    if not url:
        _unavailable(f"{URL_ENV} is not set")
    try:
        conn = postgres.connect(url, driver=psycopg)
    except postgres.DatabaseUnavailableError:
        _unavailable("the Postgres server cannot be reached")
    schema = "medici_test_" + secrets.token_hex(4)
    with conn.cursor() as cur:
        cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        cur.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
    conn.commit()
    try:
        yield conn, schema
    finally:
        conn.rollback()
        with conn.cursor() as cur:
            cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
        conn.commit()
        conn.close()


def _pg_columns(conn, schema: str) -> dict[str, list[tuple[str, bool]]]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT table_name, column_name, is_nullable FROM information_schema.columns"
            " WHERE table_schema = %s AND table_name <> 'schema_migrations'"
            " ORDER BY table_name, ordinal_position",
            (schema,),
        )
        tables: dict[str, list[tuple[str, bool]]] = {}
        for table, column, nullable in cur.fetchall():
            tables.setdefault(table, []).append((column, nullable == "NO"))
    return tables


def _sqlite_columns() -> dict[str, list[tuple[str, bool]]]:
    conn = sqlite_connect(":memory:")
    migrate.apply(conn, dialect="sqlite")
    names = [
        name
        for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        if not name.startswith("sqlite_") and name != "schema_migrations"
    ]
    tables = {}
    for table in sorted(names):
        rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
        tables[table] = [(row["name"], bool(row["notnull"] or row["pk"])) for row in rows]
    conn.close()
    return tables


def test_postgres_migrations_run_on_an_empty_database(pg):
    conn, schema = pg
    versions = [m.version for m in migrate.discover("postgres")]
    assert migrate.apply(conn, dialect="postgres") == versions
    assert migrate.applied_versions(conn, dialect="postgres") == versions
    assert migrate.apply(conn, dialect="postgres") == []  # a second run changes nothing
    assert _pg_columns(conn, schema) == _sqlite_columns()


def test_postgres_keys_and_cascades_work(pg):
    conn, _ = pg
    migrate.apply(conn, dialect="postgres")
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO listings (key_hash, source, company, title, url, locations, added_at,"
            " expires_at) VALUES ('k1', 'pasted', 'Northwind Example', 'Engineer',"
            " 'https://northwind.example.test/jobs/1', '[]', 't0', 't1') RETURNING id"
        )
        (listing_id,) = cur.fetchone()
        cur.execute(
            "INSERT INTO listing_people (listing_id, name, role_text, label, confidence,"
            " source_url, excerpt, company_confirmed, email_sources, guess_status)"
            " VALUES (%s, 'Robin Quillfeather', 'Recruiter', 'recruiter', 'high',"
            " 'https://northwind.example.test/team', 'Robin hires.', 1, '[]', 'unconfirmed')",
            (listing_id,),
        )
        cur.execute("DELETE FROM listings WHERE id = %s", (listing_id,))
        cur.execute("SELECT count(*) FROM listing_people")
        assert cur.fetchone() == (0,)
        with pytest.raises(errors.ForeignKeyViolation):  # there is no contact 999
            cur.execute("INSERT INTO saved_contact_checks VALUES (999, 't0')")
