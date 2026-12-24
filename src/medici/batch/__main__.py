"""``python -m medici.batch --budget 2.50``: research the live listings within a budget cap.

Listings are taken newest posting first, leaving out those that already have people. Each one gets
the same research, opt-out checks and privacy rules as opening it in the app. Nothing is sent.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from collections.abc import Sequence
from datetime import UTC, datetime

from medici.batch.budget import Budget
from medici.batch.command import (
    ESTIMATE_NOTE,
    Refused,
    add_common_arguments,
    allow_any_text,
    check_keys,
    open_database,
)
from medici.batch.report import build_report, to_table
from medici.batch.runner import (
    BatchResult,
    FetcherPool,
    ListingRun,
    MakeTools,
    OptOutCheckFailed,
    run_batch,
)
from medici.listings.store import list_live, list_people
from medici.logging.names import saved_names
from medici.logging.safe import RedactingFilter, install
from medici.research.run import tools_from_env


def _at_least_one(text: str) -> int:
    if not text.isdecimal() or int(text) < 1:
        raise argparse.ArgumentTypeError("give a whole number of at least 1")
    return int(text)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m medici.batch", description=__doc__)
    add_common_arguments(parser)
    parser.add_argument(
        "--limit",
        type=_at_least_one,
        metavar="N",
        help="research at most this many listings (default: all of them, until the cap)",
    )
    parser.add_argument(
        "--again",
        action="store_true",
        help="also research listings that already have people; replaces any you have not confirmed",
    )
    return parser


def _choose(
    conn: sqlite3.Connection, *, now: datetime, limit: int | None, again: bool
) -> list[int]:
    """The listings to research, and a line saying which."""
    live = [listing.id for listing in list_live(conn, now=now)]
    left = live if again else [n for n in live if not list_people(conn, n, now=now)]
    chosen = left[:limit]
    done = f" ({len(live) - len(left)} already with people)" if len(left) < len(live) else ""
    if chosen:
        print(f"Researching {len(chosen)} of {len(live)} live listings{done}.")
    else:
        print(f"Nothing to research: {len(live)} live listings{done}.")
    return chosen


def main(
    argv: Sequence[str] | None = None,
    *,
    make_tools: MakeTools = tools_from_env,
    pool: FetcherPool | None = None,
    mask: RedactingFilter | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    if mask:
        mask.names_from(lambda: saved_names(args.db))
    allow_any_text()
    now = datetime.now(UTC)
    try:
        check_keys()
        with open_database(args.db) as conn:
            chosen = _choose(conn, now=now, limit=args.limit, again=args.again)
            if not chosen:
                return 0
            print(f"Stopping at ${args.budget}. {ESTIMATE_NOTE}\n", flush=True)
            return _research(
                conn, chosen, now=now, budget=Budget(args.budget), make_tools=make_tools, pool=pool
            )
    except Refused as error:
        print(f"medici: {error}", file=sys.stderr)
        return 1


def _research(
    conn: sqlite3.Connection,
    chosen: Sequence[int],
    *,
    now: datetime,
    budget: Budget,
    make_tools: MakeTools,
    pool: FetcherPool | None,
) -> int:
    """Run the batch and print its report, also when it is cut short: money was spent."""
    finished: list[ListingRun] = []

    def show(run: ListingRun) -> None:
        finished.append(run)
        if run.status != "skipped":
            place = f"[{len(finished)}/{len(chosen)}]"
            print(
                f"{place} listing {run.listing_id}: {run.status}, people saved: {run.people}",
                flush=True,
            )

    problem = None
    try:
        result = run_batch(
            conn, chosen, now=now, budget=budget, make_tools=make_tools, pool=pool, on_run=show
        )
    except KeyboardInterrupt:
        problem = "Stopped."
    except OptOutCheckFailed:
        problem = "An opt-out check failed, so the run was stopped."
    except Exception as error:  # noqa: BLE001 - a trace could print names from a page
        problem = f"Unexpected error ({type(error).__name__}), so the run was stopped."
    if problem:
        # ``budget.spent`` also counts the listing that was cut off.
        seconds = sum(run.seconds for run in finished)
        result = BatchResult(tuple(finished), budget.spent, seconds, stopped=None)
    print("\n" + to_table(build_report(result, budget=budget)), end="", flush=True)
    if problem:
        print(f"medici: {problem} Nothing half done was saved.", file=sys.stderr)
        return 1
    return 0 if result.count("done") else 1


if __name__ == "__main__":
    # Installed here, before anything else runs, and not in main(): it changes the whole process,
    # which a test that calls main() must not do to the tests after it.
    raise SystemExit(main(mask=install()))
