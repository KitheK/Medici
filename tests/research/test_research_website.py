"""The company's website for a listed job, found when people are looked for (E11-3).

All companies are invented, and nobody is asked: ``find`` stands in for the search.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from medici.agent.tools import build_tools
from medici.batch.budget import Budget
from medici.batch.runner import FetcherPool, run_batch
from medici.listings.models import RawListing
from medici.listings.store import add_listings, get_listing, init_listings, list_live
from medici.refresh.run import refresh
from medici.research import website
from medici.research.run import Tools, research_listing
from medici.store.db import connect, init_schema
from tests.batch.batch_fixture import NOW as BATCH_NOW
from tests.batch.batch_fixture import Rig, database
from tests.research.test_research_run import FakeFetcher, FakeSearch

NOW = datetime(2026, 12, 31, tzinfo=UTC)
ROW = RawListing(
    "boards", "Oakmoss", "Intern", "https://jobs.lever.co/oakmoss/1", (), NOW, None, "Python."
)


@pytest.fixture
def conn():
    connection = connect(":memory:")
    init_schema(connection)
    init_listings(connection)
    yield connection
    connection.close()


@pytest.fixture
def asked(monkeypatch):
    """The listings whose website was looked for."""
    calls = []

    def find(raw):
        calls.append(raw)
        return "oakmoss.example.test"

    monkeypatch.setattr(website, "find_website", find)
    return calls


def add(conn, **changes) -> int:
    add_listings(conn, [replace(ROW, **changes)], now=NOW)
    return list_live(conn, now=NOW)[0].id


def saved(conn, listing_id: int) -> str | None:
    return get_listing(conn, listing_id, now=NOW).raw.company_domain


def tools(crawled: list) -> Tools:
    def crawl(url, fetcher):
        crawled.append((url, fetcher))
        return []

    return Tools(None, FakeSearch(), FakeFetcher(), lambda _: False, lambda _: True, crawl)


def test_the_app_finds_the_website_saves_it_and_reads_it(conn, asked, monkeypatch):
    crawled = []
    monkeypatch.setattr("medici.research.run.tools_from_env", lambda *_: tools(crawled))
    listing_id = add(conn)
    research_listing(conn, listing_id, now=NOW)
    assert saved(conn, listing_id) == "oakmoss.example.test"
    ((url, fetcher),) = crawled
    assert url == "https://oakmoss.example.test/"
    assert "oakmoss.example.test" in fetcher._company_hosts
    research_listing(conn, listing_id, now=NOW)
    assert len(asked) == 1  # it is saved, so it is not looked for again


def test_a_batch_finds_it_too_and_uses_the_companys_own_fetcher(conn, asked):
    crawled, hosts = [], []

    def make(allowed):
        hosts.append(allowed)
        return FakeFetcher()

    listing_id = add(conn)
    result = run_batch(
        conn,
        [listing_id],
        now=NOW,
        budget=Budget("1"),
        make_tools=lambda _conn, _posting: tools(crawled),
        pool=FetcherPool(make),
    )
    assert result.count("done") == 1
    assert saved(conn, listing_id) == "oakmoss.example.test"
    assert crawled[0][0] == "https://oakmoss.example.test/"
    assert hosts == [frozenset({"oakmoss.example.test", "www.oakmoss.example.test"})]


@pytest.mark.privacy
def test_nothing_is_looked_up_before_the_keys_are_there(conn, asked, monkeypatch):
    def missing(*_):
        raise RuntimeError("no opt-out key")

    monkeypatch.setattr("medici.research.run.tools_from_env", missing)
    listing_id = add(conn)
    with pytest.raises(RuntimeError):
        research_listing(conn, listing_id, now=NOW)
    with pytest.raises(RuntimeError):
        run_batch(conn, [listing_id], now=NOW, budget=Budget("1"), make_tools=missing)
    assert asked == []


def test_a_website_that_is_there_is_kept_and_not_looked_for(conn, asked):
    listing_id = add(conn, company_domain="own.example.test")
    listing = get_listing(conn, listing_id, now=NOW)
    assert website.with_website(conn, listing, now=NOW) == listing
    assert asked == []


def test_one_that_was_saved_meanwhile_is_kept(conn, asked):
    listing_id = add(conn)
    before = get_listing(conn, listing_id, now=NOW)
    conn.execute("UPDATE listings SET company_domain = 'own.example.test'")
    assert website.with_website(conn, before, now=NOW).raw.company_domain == "own.example.test"
    assert asked


def test_when_none_is_found_the_next_search_looks_again(conn, monkeypatch):
    answers = [None, "oakmoss.example.test"]
    monkeypatch.setattr(website, "find_website", lambda _raw: answers.pop(0))
    listing = get_listing(conn, add(conn), now=NOW)
    assert website.with_website(conn, listing, now=NOW).raw.company_domain is None
    assert website.with_website(conn, listing, now=NOW).raw.company_domain
    assert answers == []


@pytest.mark.privacy
def test_a_search_that_breaks_says_nothing_and_stops_nothing(monkeypatch, caplog):
    class Broken:
        def website(self, company, _sites):
            raise ValueError(company)

    monkeypatch.setattr(website, "_sites", Broken)
    assert website.find_website(ROW) is None
    assert "akmoss" not in caplog.text


@pytest.mark.privacy
def test_only_the_company_its_link_and_its_text_are_used(monkeypatch):
    given = []

    class Recorder:
        def website(self, company, sites):
            given.extend([company, *(site.domain for site in sites)])
            return None

    monkeypatch.setattr(website, "_sites", Recorder)
    website.find_website(replace(ROW, description="See https://www.linkedin.com/in/x"))
    assert given == ["Oakmoss", "https://jobs.lever.co/oakmoss", "oakmoss.com", "oakmoss.ca"]


@pytest.mark.privacy
def test_a_refresh_looks_for_no_website(conn, asked):
    add(conn)
    other = replace(ROW, url="https://jobs.lever.co/oakmoss/2")
    refresh(conn, {"boards": lambda: [ROW, other]}, now=NOW)
    listings = list_live(conn, now=NOW)
    assert [row.raw.company_domain for row in listings] == [None, None]
    assert asked == []


def test_the_agent_finds_it_too(asked):
    rig = Rig()
    conn, (listing_id,) = database(1)
    conn.execute("UPDATE listings SET company_domain = NULL")
    conn.commit()
    given = build_tools(
        conn,
        now=BATCH_NOW,
        budget=Budget("1"),
        approve=lambda *_: True,
        make_tools=rig.make_tools,
        pool=FetcherPool(rig.make_fetcher),
    )
    assert given["research_listing"].run({"listing_id": listing_id})["status"] == "done"
    assert conn.execute("SELECT company_domain FROM listings").fetchone()[0]
    assert len(asked) == 1
    conn.close()
