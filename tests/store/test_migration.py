"""A database created with the first contacts table keeps its rows."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from medici.optout.service import PersonKey, opt_out_person
from medici.store import contacts
from medici.store.db import LEGACY_OWNER_ID, connect, init_schema

NOW = datetime(2026, 1, 15, tzinfo=UTC)
OLD_DDL = """
CREATE TABLE contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    role_text TEXT NOT NULL,
    source_url TEXT NOT NULL,
    excerpt TEXT NOT NULL,
    saved INTEGER NOT NULL DEFAULT 0 CHECK (saved IN (0, 1)),
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE suppressions (
    identifier_hmac TEXT PRIMARY KEY NOT NULL,
    created_at TEXT NOT NULL
);
"""


@pytest.fixture
def old_db(tmp_path, suppression_key):  # noqa: ARG001
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(OLD_DDL)
    for row_id, name, saved, days in ((3, "Pat Old", 1, 180), (7, "Sam Old", 0, 30)):
        conn.execute(
            "INSERT INTO contacts VALUES (?, ?, 'team', 'https://example.test/team', ?, ?, ?, ?)",
            (
                row_id,
                name,
                f"{name} builds things.",
                saved,
                (NOW + timedelta(days=days)).isoformat(),
                NOW.isoformat(),
            ),
        )
    conn.execute("INSERT INTO suppressions VALUES ('abc', ?)", (NOW.isoformat(),))
    conn.commit()
    conn.close()
    conn = connect(path)
    yield conn
    conn.close()


def test_old_rows_survive_under_the_legacy_owner(old_db):
    init_schema(old_db)
    init_schema(old_db)  # running it again changes nothing
    rows = contacts.list_contacts(old_db, owner_id=LEGACY_OWNER_ID, now=NOW)
    assert [(r.id, r.name, r.saved, r.company) for r in rows] == [
        (3, "Pat Old", True, ""),
        (7, "Sam Old", False, ""),
    ]
    assert [r.expires_at for r in rows] == [NOW + timedelta(days=180), NOW + timedelta(days=30)]
    assert all(r.last_verified_at == r.created_at == NOW for r in rows)
    assert old_db.execute("SELECT identifier_hmac FROM suppressions").fetchone()[0] == "abc"


def test_migrated_table_still_requires_owner_and_company(old_db):
    init_schema(old_db)
    with pytest.raises(sqlite3.IntegrityError):
        old_db.execute(
            "INSERT INTO contacts (name, role_text, source_url, excerpt, expires_at, created_at)"
            " VALUES ('a', 'b', 'c', 'd', 'e', 'f')"
        )


def test_failed_migration_leaves_the_old_table_untouched(old_db):
    old_db.execute("CREATE TABLE contacts_old (x)")  # makes the rename step fail
    old_db.commit()
    with pytest.raises(sqlite3.OperationalError):
        init_schema(old_db)
    assert old_db.execute("SELECT COUNT(*) FROM contacts").fetchone()[0] == 2


@pytest.mark.privacy
def test_old_row_without_a_company_is_deleted_when_that_name_opts_out(old_db, suppression_key):
    """Its company was never recorded, so the row cannot be shown to be someone else."""
    init_schema(old_db)
    opt_out_person(old_db, PersonKey("Pat Old", "Example Robotics"), key=suppression_key)
    rows = contacts.list_contacts(old_db, owner_id=LEGACY_OWNER_ID, now=NOW)
    assert [r.name for r in rows] == ["Sam Old"]
