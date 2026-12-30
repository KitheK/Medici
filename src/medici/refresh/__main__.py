"""``python -m medici.refresh``: load today's listings, or print how to do so every day."""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from collections.abc import Callable, Mapping
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from medici.listings.models import RawListing
from medici.logging.names import saved_names
from medici.logging.safe import RedactingFilter, install
from medici.refresh.reader import HttpsReader
from medici.refresh.run import (
    DESCRIPTIONS,
    RefreshReport,
    RefreshRunning,
    SourceReport,
    needs_refresh,
    refresh,
    refresh_if_due,
)
from medici.refresh.schedule import instructions
from medici.store.db import connect

DATABASE_ENV = "MEDICI_DB"
DEFAULT_DATABASE = "data/medici.db"
ALREADY_RUNNING = 3
LIST_HOST = "raw.githubusercontent.com"

Sources = Mapping[str, Callable[[], list[RawListing]]]


def remember_lists(get_text: Callable[[str], str]) -> Callable[[str], str]:
    """Read each repository file once a run: both the listings and the board links come from it.

    Board feeds are read once anyway, so they are not kept.
    """
    kept: dict[str, str] = {}

    def read(url: str) -> str:
        if urlsplit(url).hostname != LIST_HOST:
            return get_text(url)
        if url not in kept:
            kept[url] = get_text(url)
        return kept[url]

    return read


def real_sources(
    conn: sqlite3.Connection,
    now: datetime,
    *,
    get_text: Callable[[str], str] | None = None,
    new_reader: Callable[[], Any] | None = None,
) -> Sources:
    """The two repositories, the job boards of every company they link to, then the own page of
    each listing that still has no description."""
    get_text = remember_lists(get_text or HttpsReader())

    # Imported inside each source, so that a problem in one is reported and the rest still run.
    def simplify() -> list[RawListing]:
        from medici.sources.lists import fetch_simplify

        return fetch_simplify(get_text, now=now)

    def canadian() -> list[RawListing]:
        from medici.sources.lists import fetch_canadian

        return fetch_canadian(get_text, now=now)

    def boards() -> list[RawListing]:
        from medici.sources.boards import BoardSchedule, companies_from_links, fetch_boards
        from medici.sources.lists import canadian_links, simplify_links

        links = simplify_links(get_text, now=now) | canadian_links(get_text)
        companies = companies_from_links(links)
        if not companies:
            raise LookupError("no repository role links to a job board")
        # The schedule keeps its place in its own table, so each run reads the boards that waited
        # longest.
        return fetch_boards(get_text, companies, now=now, schedule=BoardSchedule(conn))

    def postings() -> list[RawListing]:
        from medici.sources.postings.read import PostingReader, fetch_descriptions

        return fetch_descriptions(conn, new_reader or PostingReader, now=now)

    return {"simplify": simplify, "canadian": canadian, "boards": boards, DESCRIPTIONS: postings}


def main(
    argv: list[str] | None = None,
    *,
    make_sources: Callable[[sqlite3.Connection, datetime], Sources] = real_sources,
    mask: RedactingFilter | None = None,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m medici.refresh", description=__doc__)
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(os.environ.get(DATABASE_ENV) or DEFAULT_DATABASE),
        help=f"database file (default: ${DATABASE_ENV} or {DEFAULT_DATABASE})",
    )
    parser.add_argument(
        "--schedule",
        action="store_true",
        help="print the commands for daily and start-up runs and stop; installs nothing",
    )
    parser.add_argument(
        "--if-due",
        action="store_true",
        help="refresh only if the last successful run is over 24 hours old (for start-up)",
    )
    args = parser.parse_args(argv)
    database = args.db.absolute()
    if mask:
        mask.names_from(lambda: saved_names(database))
    if args.schedule:
        print(instructions(Path(sys.executable), database))
        return 0
    database.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)
    with closing(connect(database)) as conn:
        try:
            if args.if_due:
                report = None
                if needs_refresh(conn, now):  # also asked again under the lock
                    report = refresh_if_due(conn, make_sources(conn, now), now=now)
            else:
                report = refresh(conn, make_sources(conn, now), now=now)
        except RefreshRunning:
            print("A refresh is already running.", file=sys.stderr)
            return ALREADY_RUNNING
    if report is None:
        print("Refresh not due: the last one was less than 24 hours ago.")
        return 0
    _show(report)
    return 0 if report.loaded else 1


def _show(report: RefreshReport) -> None:
    print(f"{report.removed} expired listings removed")
    for source in report.sources:
        print(f"{source.name}: {_outcome(source)}")


def _outcome(source: SourceReport) -> str:
    if source.error:
        return f"failed ({source.error})"
    if source.name == DESCRIPTIONS:
        return f"{source.duplicate} descriptions added"
    return (
        f"{source.added} added, {source.duplicate} already here, "
        f"{source.already_expired} expired before, {source.over_limit} over the limit"
    )


if __name__ == "__main__":
    # Installed here, before anything else runs, and not in main(): it changes the whole process,
    # which a test that calls main() must not do to the tests after it.
    raise SystemExit(main(mask=install()))
