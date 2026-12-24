"""Research on a listing whose domain must not be read (issue E14-5).

The domain comes from an untrusted posting. Real tools and the real crawl, with the model, web
search and name lookup replaced: a listener on this computer shows whether anything was sent.
"""

from __future__ import annotations

import http.server
import socket
import threading
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from medici.discovery import SearchAnswer
from medici.fetch import Fetcher
from medici.listings.models import RawListing
from medici.listings.store import add_listings, init_listings, list_live
from medici.model.fake import FakeModelClient
from medici.posting import Posting
from medici.research.run import research_listing, tools_from_env
from medici.store.db import connect, init_schema
from medici.store.suppression import SUPPRESSION_KEY_ENV

NOW = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)
KEY = "test-only-suppression-key-32-bytes-min!!"
REFUSED = ["127.0.0.1", "127.1", "0x7f.1", "localhost", "files.local", "linkedin.com"]


class RecordingSearch:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def search(self, prompt: str, *, max_searches: int) -> SearchAnswer:  # noqa: ARG002
        self.prompts.append(prompt)
        return SearchAnswer(text="", citations=(), searches=1)


@pytest.fixture
def search(monkeypatch):
    fake = RecordingSearch()
    monkeypatch.setenv(SUPPRESSION_KEY_ENV, KEY)
    monkeypatch.setattr("medici.model.config.client_from_env", lambda: FakeModelClient([]))
    monkeypatch.setattr(
        "medici.discovery.search.AnthropicSearchClient.from_env", staticmethod(lambda: fake)
    )
    monkeypatch.setattr("medici.email.mx.lookup_mx", lambda _host: None)
    monkeypatch.setattr("medici.fetch.ratelimit.time.sleep", lambda _seconds: None)
    return fake


@pytest.fixture
def looked_up(monkeypatch):
    """Every name the fetcher looks up. Each leads to this computer.

    Only the fetcher's own lookup is replaced: another test's background thread may use
    ``socket`` at the same moment.
    """
    names: list[str] = []

    def resolve(host, _port):
        names.append(host)
        return ["127.0.0.1"]

    monkeypatch.setattr("medici.fetch.connect.system_resolve", resolve)
    return names


@pytest.fixture
def conn():
    connection = connect(":memory:")
    init_schema(connection)
    init_listings(connection)
    yield connection
    connection.close()


def _listing(conn, domain: str) -> int:
    raw = RawListing(
        source="pasted",
        company="Brightwater Sonics",
        title="Software Development Co-op",
        url="https://jobs.example.test/brightwater/coop",
        locations=("Vancouver, BC",),
        posted_at=NOW,
        company_domain=domain,
        description="Write C++ and Python for handheld ultrasound devices.",
    )
    add_listings(conn, [raw], now=NOW)
    return list_live(conn, now=NOW)[0].id


def _posting(domain: str | None) -> Posting:
    return Posting(
        company="Brightwater Sonics", domain=domain, title="Co-op", team_text="", named_contact=None
    )


@pytest.mark.parametrize("domain", REFUSED)
def test_a_refused_domain_is_not_read_and_web_search_still_runs(conn, search, looked_up, domain):
    assert research_listing(conn, _listing(conn, domain), now=NOW) == []
    assert looked_up == []
    assert search.prompts


@pytest.mark.parametrize("domain", REFUSED)
def test_a_fetcher_from_elsewhere_reads_nothing_either(conn, search, looked_up, domain):
    """The batch and the agent swap in their own fetcher, made straight from the domain."""
    tools = replace(
        tools_from_env(conn, _posting(domain)), fetcher=Fetcher(company_hosts=frozenset({domain}))
    )
    research_listing(conn, _listing(conn, domain), now=NOW, tools=tools)
    assert looked_up == []


@pytest.mark.integration
def test_a_public_name_that_leads_here_is_not_read(conn, search, looked_up, monkeypatch):
    asked: list[str] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def handle(self):
            asked.append("connected")

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(  # whatever address and port is dialled, it is this server that answers
        "medici.fetch.connect.system_connect",
        lambda _address, _port, timeout: socket.create_connection(server.server_address, timeout),
    )
    try:
        assert research_listing(conn, _listing(conn, "brightwater.example"), now=NOW) == []
    finally:
        server.shutdown()
        server.server_close()
    assert "brightwater.example" in looked_up  # it was tried,
    assert asked == []  # and stopped before connecting
    assert search.prompts


def test_www_and_the_bare_name_are_one_site_for_research_too(conn, search):
    fetcher = tools_from_env(conn, _posting("www.realcompany.example")).fetcher
    assert fetcher._company_hosts == {  # noqa: SLF001
        "realcompany.example",
        "www.realcompany.example",
    }


def test_no_domain_allows_no_company_site(conn, search):
    assert tools_from_env(conn, _posting(None)).fetcher._company_hosts == frozenset()  # noqa: SLF001


@pytest.mark.parametrize("domain", ["brightwater.example.", " BrightWater.example"])
def test_a_domain_copied_with_its_full_stop_is_still_read(conn, search, domain):
    started: list[str] = []
    tools = replace(
        tools_from_env(conn, _posting(domain)),
        crawl=lambda url, _fetcher: started.append(url) or [],
    )
    research_listing(conn, _listing(conn, domain), now=NOW, tools=tools)
    assert started == ["https://brightwater.example/"]
