"""Research many listings in turn, at one request per second per host, within a budget cap.

Each listing runs through ``research_listing``, with the same opt-out checks and privacy rules as
a single run. The batch adds three things:

- One fetcher per company domain, from a ``FetcherPool``. A fetcher only reaches the hosts it is
  given, and its rate limiter spaces requests to each host one second apart, so listings at the
  same company share that one limit. Batches that use the default fetchers share one pool for
  the life of the process, so the limit carries over from one batch to the next. (Batches do not
  run concurrently: a pool is not thread-safe.)
- A budget: every model call and web search is checked against the cap, as estimated, before it
  is made (see ``medici.batch.budget``). When the next call might pass the cap the listing in
  progress stops before anything is saved for it, and the listings after it are skipped.
- A record per listing of what it used and how long it took, for the run report.

A listing that is gone or whose model or search call fails is recorded as failed and the batch
goes on. A failed opt-out check stops the whole batch, as it stops a single run.
"""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

from medici.batch.budget import Budget, BudgetExhausted, MeteredClient, MeteredSearch, Usage
from medici.fetch import Fetcher
from medici.listings import store
from medici.logging.safe import get_logger
from medici.model.client import ModelError
from medici.posting import Posting
from medici.research.run import Tools, posting_for, research_listing, tools_from_env
from medici.research.website import with_website
from medici.store.identity import PersonKey

log = get_logger(__name__)

Status = Literal["done", "failed", "stopped", "skipped"]
MakeTools = Callable[[sqlite3.Connection, Posting], Tools]
MakeFetcher = Callable[[frozenset[str]], Fetcher]


class OptOutCheckFailed(Exception):  # noqa: N818 - the name says what happened
    """An opt-out check raised. Nobody may be saved without one, so the batch stops."""


@dataclass(frozen=True, slots=True)
class ListingRun:
    """What one listing's research did. Ids, counts and timings only."""

    listing_id: int
    status: Status
    people: int = 0
    usage: Usage = Usage()
    seconds: float = 0.0
    error: str | None = None  # the exception's class name; its message could quote a page


@dataclass(frozen=True, slots=True)
class BatchResult:
    runs: tuple[ListingRun, ...]
    usage: Usage
    seconds: float
    stopped: Literal["budget"] | None  # why the batch ended early, if it did

    def count(self, status: Status) -> int:
        return sum(run.status == status for run in self.runs)


def _default_fetcher(hosts: frozenset[str]) -> Fetcher:
    return Fetcher(company_hosts=hosts)


class FetcherPool:
    """One fetcher per company domain, made when first needed.

    ``www.`` and the bare name are one site, as everywhere else (``medici.fetch.company``).
    """

    def __init__(self, make: MakeFetcher) -> None:
        self._make = make
        self._made: dict[str, Fetcher] = {}

    def for_domain(self, domain: str | None) -> Fetcher:
        key = (domain or "").strip().lower().rstrip(".").removeprefix("www.")
        if key not in self._made:
            self._made[key] = self._make(frozenset({key, f"www.{key}"}) if key else frozenset())
        return self._made[key]


# The default fetchers, kept for the life of the process so every batch shares their limits.
SHARED_POOL = FetcherPool(_default_fetcher)


def _checked(is_suppressed: Callable[[PersonKey], bool]) -> Callable[[PersonKey], bool]:
    def check(person: PersonKey) -> bool:
        try:
            return is_suppressed(person)
        except Exception as exc:
            raise OptOutCheckFailed(type(exc).__name__) from exc

    return check


def _batch_tools(tools: Tools, fetcher: Fetcher, budget: Budget) -> Tools:
    return replace(
        tools,
        client=MeteredClient(tools.client, budget),
        search=MeteredSearch(tools.search, budget) if tools.search is not None else None,
        fetcher=fetcher,
        is_suppressed=_checked(tools.is_suppressed),
    )


def run_batch(
    conn: sqlite3.Connection,
    listing_ids: Iterable[int],
    *,
    now: datetime,
    budget: Budget,
    make_tools: MakeTools = tools_from_env,
    make_fetcher: MakeFetcher = _default_fetcher,
    pool: FetcherPool | None = None,
    clock: Callable[[], float] = time.monotonic,
    on_run: Callable[[ListingRun], None] | None = None,
) -> BatchResult:
    """Research each listing once, in the order given, until done or the budget runs out.

    ``make_tools`` builds a listing's tools (a fresh web search client each time: one allows
    five searches); the batch replaces its fetcher with the shared one for the listing's domain,
    from ``pool``. With no pool, the default fetchers come from ``SHARED_POOL`` and any other
    ``make_fetcher`` gets a new pool for this batch. ``on_run`` is given each listing's record
    as soon as it is made, so a caller can show progress and keep what was done if the batch is
    cut short.
    """
    if pool is not None:
        fetchers = pool
    elif make_fetcher is _default_fetcher:
        fetchers = SHARED_POOL
    else:
        fetchers = FetcherPool(make_fetcher)
    runs: list[ListingRun] = []

    def add(run: ListingRun) -> None:
        runs.append(run)
        if on_run is not None:
            on_run(run)

    stopped: Literal["budget"] | None = None
    for listing_id in dict.fromkeys(listing_ids):
        if stopped or budget.remaining <= 0:
            stopped = "budget"
            add(ListingRun(listing_id, "skipped"))
            continue
        run = _run_one(
            conn,
            listing_id,
            now=now,
            budget=budget,
            make_tools=make_tools,
            fetchers=fetchers,
            clock=clock,
        )
        log.info(
            "batch listing=%s status=%s people=%s seconds=%.2f",
            run.listing_id,
            run.status,
            run.people,
            run.seconds,
        )
        add(run)
        if run.status == "stopped":
            stopped = "budget"
    total = sum((run.usage for run in runs), start=Usage())
    seconds = sum(run.seconds for run in runs)
    log.info("batch listings=%s stopped=%s seconds=%.2f", len(runs), stopped, seconds)
    return BatchResult(runs=tuple(runs), usage=total, seconds=seconds, stopped=stopped)


def _run_one(
    conn: sqlite3.Connection,
    listing_id: int,
    *,
    now: datetime,
    budget: Budget,
    make_tools: MakeTools,
    fetchers: FetcherPool,
    clock: Callable[[], float],
) -> ListingRun:
    started, before = clock(), budget.spent

    def record(status: Status, *, people: int = 0, error: str | None = None) -> ListingRun:
        return ListingRun(
            listing_id, status, people, budget.spent - before, clock() - started, error
        )

    listing = store.get_listing(conn, listing_id, now=now)
    if listing is None:
        return record("failed", error=LookupError.__name__)
    made = make_tools(conn, posting_for(listing.raw))  # first: a missing key stops all
    domain = with_website(conn, listing, now=now).raw.company_domain
    tools = _batch_tools(made, fetchers.for_domain(domain), budget)
    try:
        people = research_listing(conn, listing_id, now=now, tools=tools)
    except BudgetExhausted:
        return record("stopped")
    except (LookupError, ModelError) as exc:
        return record("failed", error=type(exc).__name__)
    return record("done", people=len(people))
