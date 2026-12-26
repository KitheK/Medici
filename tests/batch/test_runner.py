"""E9-1: research many listings, one request per second per host, stopping cleanly at the cap."""

from __future__ import annotations

import logging
from dataclasses import replace
from decimal import Decimal

import pytest
from batch_fixture import HOSTS, NOW, PEOPLE, OneSearch, Rig, database

from medici.batch import runner
from medici.batch.budget import Budget
from medici.batch.runner import FetcherPool, OptOutCheckFailed, run_batch
from medici.fetch.ratelimit import DEFAULT_INTERVAL
from medici.listings.store import list_people
from medici.logging.safe import EMAIL
from medici.model.client import ModelError

PLENTY = Decimal("100")
# The fake clock adds up floats, so one second can come out a hair short.
SECOND = DEFAULT_INTERVAL - 1e-9


@pytest.fixture
def batch():
    conn, ids = database(100)
    yield conn, ids
    conn.close()


def _gaps(times: list[float]) -> list[float]:
    return [later - earlier for earlier, later in zip(times, times[1:], strict=False)]


def test_100_fixture_postings_are_processed_at_one_request_per_second_per_host(batch):
    conn, ids = batch
    rig = Rig()
    result = run_batch(
        conn,
        ids,
        now=NOW,
        budget=Budget(PLENTY),
        make_tools=rig.make_tools,
        make_fetcher=rig.make_fetcher,
        clock=rig.clock,
    )

    assert result.stopped is None
    assert [run.listing_id for run in result.runs] == ids
    assert {run.status for run in result.runs} == {"done"}
    assert all(run.people > 0 for run in result.runs)
    assert all(list_people(conn, listing_id, now=NOW) for listing_id in ids)

    by_host = rig.transport.times()
    assert set(by_host) == set(HOSTS)
    for times in by_host.values():
        assert len(times) > 20  # every listing on the host fetched pages
        assert min(_gaps(times)) >= SECOND
    # The limit is per host, not one limit for all of them.
    every = sorted(at for _host, at in rig.transport.requests)
    assert min(_gaps(every)) < SECOND


def test_listings_on_the_same_host_share_one_fetcher_and_so_one_limiter(batch):
    conn, ids = batch
    rig = Rig()
    run_batch(
        conn,
        ids,
        now=NOW,
        budget=Budget(PLENTY),
        make_tools=rig.make_tools,
        make_fetcher=rig.make_fetcher,
        clock=rig.clock,
    )
    assert sorted(rig.fetchers) == sorted(frozenset({host, f"www.{host}"}) for host in HOSTS)


def test_the_batch_stops_cleanly_at_the_cap(batch):
    conn, ids = batch
    rig = Rig(search=OneSearch())
    budget = Budget("0.05")
    result = run_batch(
        conn,
        ids,
        now=NOW,
        budget=budget,
        make_tools=rig.make_tools,
        make_fetcher=rig.make_fetcher,
        clock=rig.clock,
    )

    assert result.stopped == "budget"
    statuses = [run.status for run in result.runs]
    done = statuses.count("done")
    assert 0 < done < 100
    # Done listings first, then the one the cap stopped, then the ones never started.
    assert statuses == ["done"] * done + ["stopped"] + ["skipped"] * (99 - done)
    assert budget.spent.cost <= budget.limit
    assert result.usage == budget.spent

    stopped = result.runs[done]
    assert list_people(conn, stopped.listing_id, now=NOW) == []  # nothing half saved
    for run in result.runs[done + 1 :]:
        assert run.usage.cost == 0 and run.people == 0
        assert list_people(conn, run.listing_id, now=NOW) == []

    # Running again on the same budget uses only what is left, and stops again.
    again = run_batch(
        conn,
        ids,
        now=NOW,
        budget=budget,
        make_tools=rig.make_tools,
        make_fetcher=rig.make_fetcher,
        clock=rig.clock,
    )
    assert budget.spent.cost <= budget.limit
    assert again.stopped == "budget"
    assert {run.status for run in again.runs} <= {"stopped", "skipped"}


def test_a_spent_budget_starts_no_listing(batch):
    conn, ids = batch
    rig = Rig()
    budget = Budget("0.01")
    budget.charge(replace(budget.spent, cost=Decimal("0.01")))
    result = run_batch(
        conn,
        ids[:3],
        now=NOW,
        budget=budget,
        make_tools=rig.make_tools,
        make_fetcher=rig.make_fetcher,
        clock=rig.clock,
    )
    assert [run.status for run in result.runs] == ["skipped"] * 3
    assert rig.transport.requests == [] and rig.model.calls == 0


def test_each_run_records_its_own_use_and_time(batch):
    conn, ids = batch
    rig = Rig(search=OneSearch())
    result = run_batch(
        conn,
        ids[:4],
        now=NOW,
        budget=Budget(PLENTY),
        make_tools=rig.make_tools,
        make_fetcher=rig.make_fetcher,
        clock=rig.clock,
    )
    assert sum((run.usage for run in result.runs), start=type(result.usage)()) == result.usage
    for run in result.runs:
        assert run.usage.model_calls > 0 and run.usage.searches > 0
        assert run.seconds > 0
    assert result.seconds == pytest.approx(sum(run.seconds for run in result.runs))


def test_a_listing_that_fails_is_recorded_and_the_batch_goes_on(batch):
    conn, ids = batch
    rig = Rig()

    class Broken:
        def search(self, prompt, *, max_searches):  # noqa: ARG002
            raise ModelError("web search failed: unavailable")

    def make_tools(conn_, posting):
        tools = rig.make_tools(conn_, posting)
        return replace(tools, search=Broken()) if posting.title.endswith(" 2") else tools

    gone = 10_000
    result = run_batch(
        conn,
        [*ids[:3], gone],
        now=NOW,
        budget=Budget(PLENTY),
        make_tools=make_tools,
        make_fetcher=rig.make_fetcher,
        clock=rig.clock,
    )
    by_id = {run.listing_id: run for run in result.runs}
    assert by_id[gone].status == "failed" and by_id[gone].error == "LookupError"
    failed = [run for run in result.runs if run.status == "failed"]
    assert {run.error for run in failed} == {"LookupError", "WebSearchError"}
    assert all(run.status == "done" for run in result.runs if run not in failed)
    assert result.stopped is None


def test_a_failed_opt_out_check_stops_the_whole_batch(batch):
    conn, ids = batch
    rig = Rig()

    def make_tools(conn_, posting):
        def check(_person):
            raise KeyError("suppression key")  # a LookupError, like a missing listing

        return replace(rig.make_tools(conn_, posting), is_suppressed=check)

    with pytest.raises(OptOutCheckFailed):
        run_batch(
            conn,
            ids[:3],
            now=NOW,
            budget=Budget(PLENTY),
            make_tools=make_tools,
            make_fetcher=rig.make_fetcher,
            clock=rig.clock,
        )
    assert all(list_people(conn, listing_id, now=NOW) == [] for listing_id in ids[:3])


def test_a_listing_is_run_once_even_if_asked_twice(batch):
    conn, ids = batch
    rig = Rig()
    result = run_batch(
        conn,
        [ids[0], ids[0], ids[1]],
        now=NOW,
        budget=Budget(PLENTY),
        make_tools=rig.make_tools,
        make_fetcher=rig.make_fetcher,
        clock=rig.clock,
    )
    assert [run.listing_id for run in result.runs] == [ids[0], ids[1]]


@pytest.mark.privacy
def test_a_batch_logs_no_names_or_addresses(batch, caplog, capsys):
    conn, ids = batch
    caplog.set_level(logging.DEBUG)
    rig = Rig(search=OneSearch())
    result = run_batch(
        conn,
        ids[:10],
        now=NOW,
        budget=Budget(PLENTY),
        make_tools=rig.make_tools,
        make_fetcher=rig.make_fetcher,
        clock=rig.clock,
    )
    assert result.count("done") > 0  # people were found and saved

    out, err = capsys.readouterr()
    text = "\n".join([caplog.text, out, err])
    assert EMAIL.findall(text) == []
    for name in PEOPLE:
        assert name not in text and name.split()[-1] not in text
    assert f"listing={ids[0]}" in text  # ids are logged


def test_batches_given_one_pool_keep_the_limit_between_them(batch):
    conn, ids = batch
    rig = Rig()
    pool = FetcherPool(rig.make_fetcher)
    for part in (ids[:10], ids[10:20]):
        run_batch(
            conn,
            part,
            now=NOW,
            budget=Budget(PLENTY),
            make_tools=rig.make_tools,
            pool=pool,
            clock=rig.clock,
        )
    assert len(rig.fetchers) == len(HOSTS)  # the second batch made no new fetcher
    for times in rig.transport.times().values():
        assert min(_gaps(times)) >= SECOND


def test_a_domain_written_differently_is_still_one_host():
    rig = Rig()
    pool = FetcherPool(rig.make_fetcher)
    one = pool.for_domain(HOSTS[0])
    assert pool.for_domain(HOSTS[0].upper() + ".") is one
    assert pool.for_domain(f" {HOSTS[0]} ") is one
    assert pool.for_domain(f"www.{HOSTS[0]}") is one
    assert rig.fetchers == [frozenset({HOSTS[0], f"www.{HOSTS[0]}"})]


def test_no_domain_means_no_company_site():
    rig = Rig()
    FetcherPool(rig.make_fetcher).for_domain(None)
    assert rig.fetchers == [frozenset()]


def test_batches_with_the_default_fetchers_share_one_pool(batch, monkeypatch):
    conn, ids = batch
    rig = Rig()
    monkeypatch.setattr(runner, "SHARED_POOL", FetcherPool(rig.make_fetcher))
    for part in (ids[:5], ids[5:10]):
        run_batch(
            conn,
            part,
            now=NOW,
            budget=Budget(PLENTY),
            make_tools=rig.make_tools,
            clock=rig.clock,
        )
    assert len(rig.fetchers) == len(HOSTS)
    for times in rig.transport.times().values():
        assert min(_gaps(times)) >= SECOND


def test_the_shared_pool_keeps_one_fetcher_per_domain():
    fetcher = runner.SHARED_POOL.for_domain("brightloom-9.example.test")
    assert fetcher is runner.SHARED_POOL.for_domain("Brightloom-9.example.test.")
