"""``python -m medici.network``: check the pages of your saved people again."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from medici.fetch import NotAllowed, Page, Skipped, company_fetcher
from medici.logging.names import saved_names
from medici.logging.safe import RedactingFilter, install
from medici.network import LOCAL_OWNER
from medici.network.schedule import instructions
from medici.network.verify import PageSource, ReverifyReport, reverify_saved
from medici.store.db import connect, init_schema

DATABASE_ENV = "MEDICI_DB"
DEFAULT_DATABASE = "data/medici.db"


class SavedSites:
    """Reads each saved page through its own site's fetcher, which can read nothing else."""

    def __init__(self, fetcher_for: Callable[[str], PageSource]) -> None:
        self._fetcher_for = fetcher_for
        self._fetchers: dict[str, PageSource | None] = {}

    def get(self, url: str) -> Page | Skipped:
        # `www.` and the bare name are one site, so they share one fetcher and its rate limit.
        site = (urlsplit(url).hostname or "").removeprefix("www.")
        if site not in self._fetchers:
            try:
                self._fetchers[site] = self._fetcher_for(site)
            except NotAllowed:
                self._fetchers[site] = None
        fetcher = self._fetchers[site]
        if fetcher is None:
            raise NotAllowed("this site is never read")
        return fetcher.get(url)


def main(
    argv: list[str] | None = None,
    *,
    fetcher_for: Callable[[str], PageSource] = company_fetcher,
    mask: RedactingFilter | None = None,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m medici.network", description=__doc__)
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(os.environ.get(DATABASE_ENV) or DEFAULT_DATABASE),
        help=f"database file (default: ${DATABASE_ENV} or {DEFAULT_DATABASE})",
    )
    parser.add_argument(
        "--schedule",
        action="store_true",
        help="print the command for a weekly run and stop; installs nothing",
    )
    args = parser.parse_args(argv)
    database = args.db.absolute()
    if mask:
        mask.names_from(lambda: saved_names(database))
    if args.schedule:
        print(instructions(Path(sys.executable), database))
        return 0
    if not database.is_file():
        print(f"There is no Medici database at {database}.", file=sys.stderr)
        return 1
    with closing(connect(database)) as conn:
        init_schema(conn)
        report = reverify_saved(
            conn, SavedSites(fetcher_for), owner_id=LOCAL_OWNER, now=datetime.now(UTC)
        )
    _show(report)
    return 0


def _show(report: ReverifyReport) -> None:
    """Counts only: a scheduler may keep this output, so it names nobody."""
    checked = len(report.verified) + len(report.gone) + len(report.unreachable)
    if checked:
        print(f"{_people(checked)} checked:")
        print(f"  {len(report.verified)} still named on their page, kept for another 180 days")
        print(f"  {_pages(report.gone)} gone or no longer naming them, marked on your list")
        print(f"  {_pages(report.unreachable)} could not be read, nothing changed")
    else:
        print("Nobody is saved, so there was nothing to check.")
    if report.deleted:
        print(f"{report.deleted} deleted: not confirmed for 180 days")


def _people(count: int) -> str:
    return f"{count} saved {'person' if count == 1 else 'people'}"


def _pages(ids: tuple[int, ...]) -> str:
    return f"{len(ids)} {'page' if len(ids) == 1 else 'pages'}"


if __name__ == "__main__":
    # Installed here, before anything else runs, and not in main(): it changes the whole process,
    # which a test that calls main() must not do to the tests after it.
    raise SystemExit(main(mask=install()))
