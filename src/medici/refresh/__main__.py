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

from medici.listings.models import RawListing
from medici.listings.store import list_live
from medici.refresh.reader import HttpsReader
from medici.refresh.run import RefreshReport, RefreshRunning, SourceReport, refresh
from medici.refresh.schedule import instructions
from medici.store.db import connect

DATABASE_ENV = "MEDICI_DB"
DEFAULT_DATABASE = "data/medici.db"
ALREADY_RUNNING = 3

Sources = Mapping[str, Callable[[], list[RawListing]]]


def real_sources(conn: sqlite3.Connection, now: datetime) -> Sources:
    """The two repositories, then the job boards of the companies on live listings."""
    get_text = HttpsReader()

    # Imported inside each source, so that a problem in one is reported and the rest still run.
    def simplify() -> list[RawListing]:
        from medici.sources.lists import fetch_simplify

        return fetch_simplify(get_text, now=now)

    def canadian() -> list[RawListing]:
        from medici.sources.lists import fetch_canadian

        return fetch_canadian(get_text, now=now)

    def boards() -> list[RawListing]:
        from medici.sources.boards import companies_from_links, fetch_boards

        companies = companies_from_links([item.raw.url for item in list_live(conn, now=now)])
        if not companies:
            raise LookupError("no live listing links to a job board")
        return fetch_boards(get_text, companies, now=now)

    return {"simplify": simplify, "canadian": canadian, "boards": boards}


def main(
    argv: list[str] | None = None,
    *,
    make_sources: Callable[[sqlite3.Connection, datetime], Sources] = real_sources,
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
        help="print the commands for a daily run and stop; installs nothing",
    )
    args = parser.parse_args(argv)
    database = args.db.absolute()
    if args.schedule:
        print(instructions(Path(sys.executable), database))
        return 0
    database.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)
    with closing(connect(database)) as conn:
        try:
            report = refresh(conn, make_sources(conn, now), now=now)
        except RefreshRunning:
            print("A refresh is already running.", file=sys.stderr)
            return ALREADY_RUNNING
    _show(report)
    return 0 if report.loaded else 1


def _show(report: RefreshReport) -> None:
    print(f"{report.removed} expired listings removed")
    for source in report.sources:
        print(f"{source.name}: {_outcome(source)}")


def _outcome(source: SourceReport) -> str:
    if source.error:
        return f"failed ({source.error})"
    return (
        f"{source.added} added, {source.duplicate} already here, "
        f"{source.already_expired} expired before, {source.over_limit} over the limit"
    )


if __name__ == "__main__":
    raise SystemExit(main())
