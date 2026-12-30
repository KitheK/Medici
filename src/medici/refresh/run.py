"""One refresh: remove expired listings, then add what every source has now."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator, Mapping
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from medici.listings.models import RawListing
from medici.listings.store import (
    add_listings,
    blank_opted_out,
    init_listings,
    remove_expired,
)

DUE_AFTER = timedelta(hours=24)
DESCRIPTIONS = "postings"  # the source that adds to listings and finds none

_STATE_DDL = """
CREATE TABLE IF NOT EXISTS refresh_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    last_success TEXT NOT NULL
)
"""


class RefreshRunning(Exception):
    """Raised when another run, in this program or another, is still going."""


@dataclass(frozen=True, slots=True)
class SourceReport:
    name: str
    added: int = 0
    duplicate: int = 0
    already_expired: int = 0
    over_limit: int = 0
    error: str | None = None  # the kind of error only; its text could hold anything


@dataclass(frozen=True, slots=True)
class RefreshReport:
    removed: int
    sources: tuple[SourceReport, ...]

    @property
    def loaded(self) -> bool:
        """True when at least one source of listings loaded; only such a run counts as done for the
        day."""
        return any(s.error is None for s in self.sources if s.name != DESCRIPTIONS)


def refresh(
    conn: sqlite3.Connection,
    sources: Mapping[str, Callable[[], list[RawListing]]],
    *,
    now: datetime,
) -> RefreshReport:
    """Remove expired listings, then run the sources in order. Creates its tables when missing.

    Raises RefreshRunning when another run is going. The database stays usable meanwhile.
    """
    with _only_run(conn):
        return _refresh(conn, sources, now)


def refresh_if_due(
    conn: sqlite3.Connection,
    sources: Mapping[str, Callable[[], list[RawListing]]],
    *,
    now: datetime,
) -> RefreshReport | None:
    """Make up a missed run: refresh only when ``needs_refresh`` says so, else return None.

    For start-up, by the app or a start-up task. Asking under the run's lock means that when both
    start at once, one runs, the other gets RefreshRunning or finds nothing due, and no run is
    done twice.
    """
    with _only_run(conn):
        return _refresh(conn, sources, now) if needs_refresh(conn, now) else None


def _refresh(
    conn: sqlite3.Connection,
    sources: Mapping[str, Callable[[], list[RawListing]]],
    now: datetime,
) -> RefreshReport:
    init_listings(conn)
    conn.execute(_STATE_DDL)
    removed = remove_expired(conn, now=now)
    blank_opted_out(conn)  # what an earlier version saved after an opt-out
    report = RefreshReport(
        removed, tuple(_load(conn, name, load, now) for name, load in sources.items())
    )
    if report.loaded:
        with conn:
            conn.execute(
                "INSERT OR REPLACE INTO refresh_state VALUES (1, ?)",
                (now.astimezone(UTC).isoformat(),),
            )
    return report


def _load(
    conn: sqlite3.Connection, name: str, load: Callable[[], list[RawListing]], now: datetime
) -> SourceReport:
    try:
        result = add_listings(conn, load(), now=now)
    except Exception as error:  # noqa: BLE001 - one source must not stop the others
        return SourceReport(name, error=type(error).__name__)
    return SourceReport(
        name, result.added, result.duplicate, result.already_expired, result.over_limit
    )


@contextmanager
def _only_run(conn: sqlite3.Connection) -> Iterator[None]:
    """Hold a lock on a small file next to the database.

    The system releases it even when a run is killed, so a crash never blocks the next run. An
    in-memory database belongs to one connection and needs no lock.
    """
    path = conn.execute("PRAGMA database_list").fetchone()[2]
    if not path:
        yield
        return
    with closing(sqlite3.connect(f"{path}.refresh-lock.db", timeout=0)) as lock:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode == sqlite3.SQLITE_BUSY:
                raise RefreshRunning("another refresh is still running") from None
            raise
        yield


def needs_refresh(conn: sqlite3.Connection, now: datetime) -> bool:
    """True when the last successful run is over 24 hours old, or there has been none.

    The app asks this when it starts, which makes up for a run missed while the computer was off.
    """
    conn.execute(_STATE_DDL)
    row = conn.execute("SELECT last_success FROM refresh_state").fetchone()
    if row is None:
        return True
    age = now - datetime.fromisoformat(row[0])
    return not timedelta(0) <= age <= DUE_AFTER  # below zero: the clock was wrong back then
