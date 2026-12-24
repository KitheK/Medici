"""Apply the numbered, forward-only migrations in `migrations/` to a SQLite or Postgres database.

Each migration is a pair of files, ``NNNN_name.sqlite.sql`` and ``NNNN_name.postgres.sql``, that
build the same tables. Applied versions are recorded in ``schema_migrations``; each migration runs
in its own transaction, so one that fails leaves nothing behind. The connection is any DB-API one:
``sqlite3``, or psycopg from ``medici.store.postgres.connect``.

The files are read from the repository's ``migrations/`` folder, so run from a checkout or an
editable install (``pip install -e``). A missing or empty folder is an error, never "nothing to do".
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MIGRATIONS_DIR = Path(__file__).resolve().parents[3] / "migrations"
DIALECTS = ("sqlite", "postgres")
_FILE = re.compile(r"(\d{4})_([a-z0-9_]+)\.(sqlite|postgres)\.sql")

_LEDGER = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TEXT NOT NULL
)
"""
_SELECT_VERSIONS = "SELECT version FROM schema_migrations ORDER BY version"
_RECORD = {
    "sqlite": "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
    "postgres": "INSERT INTO schema_migrations (version, name, applied_at) VALUES (%s, %s, %s)",
}


@dataclass(frozen=True, slots=True)
class Migration:
    version: int
    name: str
    path: Path

    @property
    def sql(self) -> str:
        return self.path.read_text(encoding="utf-8")

    def statements(self) -> Iterator[str]:
        """One statement at a time; comment lines are dropped. Plain DDL only (no `$$` bodies)."""
        buffer = ""
        for line in self.sql.splitlines():
            if not buffer and (not line.strip() or line.strip().startswith("--")):
                continue
            buffer += line + "\n"
            if sqlite3.complete_statement(buffer):
                yield buffer.strip()
                buffer = ""
        if buffer.strip():
            raise ValueError(f"{self.path.name} ends with an unfinished statement")


def discover(dialect: str, *, directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    """This dialect's migrations in version order. A `.sql` file with any other name is refused."""
    _check(dialect)
    if not directory.is_dir():
        raise FileNotFoundError(f"no migrations folder at {directory}")
    found = []
    for path in sorted(directory.glob("*.sql")):
        match = _FILE.fullmatch(path.name)
        if match is None:
            raise ValueError(f"{path.name} is not named NNNN_name.(sqlite|postgres).sql")
        if match[3] == dialect:
            found.append(Migration(int(match[1]), match[2], path))
    if not found:
        raise ValueError(f"no {dialect} migrations in {directory}")
    return found


def applied_versions(conn: Any, *, dialect: str = "sqlite") -> list[int]:
    _check(dialect)
    cur = conn.cursor()
    if dialect == "sqlite":
        cur.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
        )
        if cur.fetchone() is None:
            return []
    cur.execute(_SELECT_VERSIONS)
    return [int(row[0]) for row in cur.fetchall()]


def apply(
    conn: Any,
    *,
    dialect: str,
    directory: Path = MIGRATIONS_DIR,
    now: datetime | None = None,
) -> list[int]:
    """Run every migration not yet applied, oldest first. Returns the versions it ran."""
    migrations = discover(dialect, directory=directory)
    if dialect == "sqlite" and conn.in_transaction:
        raise RuntimeError("finish the open transaction before migrating")
    cur = conn.cursor()
    cur.execute(_LEDGER)
    conn.commit()
    done = set(applied_versions(conn, dialect=dialect))
    ran = []
    for migration in migrations:
        if migration.version in done:
            continue
        applied_at = (now or datetime.now(UTC)).astimezone(UTC).isoformat()
        try:
            if dialect == "sqlite":
                cur.execute("BEGIN")  # sqlite3 would otherwise commit each DDL statement
            for statement in migration.statements():
                cur.execute(statement)
            cur.execute(_RECORD[dialect], (migration.version, migration.name, applied_at))
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        ran.append(migration.version)
    return ran


def _check(dialect: str) -> None:
    if dialect not in DIALECTS:
        raise ValueError(f"unknown dialect {dialect!r}; expected one of {DIALECTS}")
