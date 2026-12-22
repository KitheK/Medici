"""SQLite connection and schema."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import overload


@overload
def connect(path: str) -> sqlite3.Connection: ...


@overload
def connect(path: Path) -> sqlite3.Connection: ...


def connect(path: str | Path = ":memory:") -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA secure_delete = ON")  # overwrite deleted personal details on disk
    return conn


# Owner of rows saved before contacts had one. Their company is stored as "" (unknown).
LEGACY_OWNER_ID = "legacy"

CONTACTS_DDL = """
CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id TEXT NOT NULL,
    name TEXT NOT NULL,
    company TEXT NOT NULL,
    role_text TEXT NOT NULL,
    source_url TEXT NOT NULL,
    excerpt TEXT NOT NULL,
    saved INTEGER NOT NULL DEFAULT 0 CHECK (saved IN (0, 1)),
    contact_point_hmacs TEXT NOT NULL,
    last_verified_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

SUPPRESSIONS_DDL = """
CREATE TABLE IF NOT EXISTS suppressions (
    identifier_hmac TEXT PRIMARY KEY NOT NULL,
    created_at TEXT NOT NULL
);
"""


def init_schema(conn: sqlite3.Connection) -> None:
    """Create the tables, and bring a first-release contacts table up to date. Safe to repeat."""
    with transaction(conn):
        columns = {row[1] for row in conn.execute("PRAGMA table_info(contacts)")}
        if columns and "owner_id" not in columns:
            _upgrade_first_release_contacts(conn)
        conn.execute(CONTACTS_DDL)
        conn.execute(SUPPRESSIONS_DDL)


def _upgrade_first_release_contacts(conn: sqlite3.Connection) -> None:
    """Keep every row and its expiry; saving was the only verification these rows had."""
    conn.execute("ALTER TABLE contacts RENAME TO contacts_old")
    conn.execute(CONTACTS_DDL)
    conn.execute(
        """
        INSERT INTO contacts (
            id, owner_id, name, company, role_text, source_url, excerpt, saved,
            contact_point_hmacs, last_verified_at, expires_at, created_at
        )
        SELECT id, ?, name, '', role_text, source_url, excerpt, saved,
            '', created_at, expires_at, created_at
        FROM contacts_old
        """,
        (LEGACY_OWNER_ID,),
    )
    conn.execute("DROP TABLE contacts_old")


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Commit on success, roll back on error. Takes the write lock first, so what the block
    reads cannot change before it writes."""
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
