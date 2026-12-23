"""A batch of invented postings over the fixture site, with a fake clock, transport and model.

Every company host serves ``fixtures/site`` through the real fetcher, robots check, crawl and
HTML-to-Markdown step. Only the transport, the clock and the model are fakes. The transport
records when each request reached each host, on the fake clock, so tests can check the rate.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlsplit

from medici.discovery import SearchAnswer
from medici.fetch import Fetcher
from medici.listings.models import RawListing
from medici.listings.store import add_listings, init_listings, list_live
from medici.research.run import Tools
from medici.store.db import connect, init_schema

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "fixtures" / "site"
NAMES = json.loads((ROOT / "fixtures" / "names.json").read_text(encoding="utf-8"))
PEOPLE: list[str] = NAMES["people"]
COMPANY = NAMES["company"]
NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
HOSTS = tuple(f"brightloom-{n}.example.test" for n in range(1, 6))
# How long one request takes on the fake clock.
LATENCY = 0.05


def postings(count: int = 100) -> list[RawListing]:
    """``count`` invented postings spread over the five hosts in turn."""
    return [
        RawListing(
            source="pasted",
            company=COMPANY,
            title=f"Software Engineering Intern {n}",
            url=f"https://jobs.example.test/brightloom/intern-{n}",
            locations=("Toronto, ON",),
            posted_at=NOW - timedelta(hours=n),
            company_domain=HOSTS[n % len(HOSTS)],
            description="Fleet Software builds the tools that run our robots. Python and data.",
        )
        for n in range(count)
    ]


def database(count: int = 100):
    """An in-memory store holding ``count`` live listings, and their ids oldest-posting last."""
    conn = connect(":memory:")
    init_schema(conn)
    init_listings(conn)
    add_listings(conn, postings(count), now=NOW)
    return conn, [listing.id for listing in list_live(conn, now=NOW)]


class Clock:
    """A clock that moves only when something sleeps or a request takes time."""

    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


class _Response:
    def __init__(self, url: str, body: bytes) -> None:
        self._url = url
        self._body = BytesIO(body)
        self.headers = EmailMessage()
        self.headers["content-type"] = "text/html; charset=utf-8"

    def read(self, n: int = -1) -> bytes:
        return self._body.read(n)

    def geturl(self) -> str:
        return self._url

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None


@dataclass
class Transport:
    """Serves ``fixtures/site`` for every host in ``HOSTS``; records (host, time) per request."""

    clock: Clock
    requests: list[tuple[str, float]] = field(default_factory=list)

    def __call__(self, req, timeout: int = 30):  # noqa: ARG002
        url = req.full_url
        parts = urlsplit(url)
        host = parts.hostname or ""
        if host not in HOSTS:
            raise OSError("only the fixture hosts are served here")
        self.requests.append((host, self.clock.now))
        self.clock.now += LATENCY
        path = SITE / parts.path.lstrip("/")
        if path.is_dir() or parts.path.endswith("/"):
            path = path / "index.html"
        if not path.is_file():
            raise HTTPError(url, 404, "not found", EmailMessage(), None)
        return _Response(url, path.read_bytes())

    def times(self) -> dict[str, list[float]]:
        by_host: dict[str, list[float]] = {}
        for host, at in self.requests:
            by_host.setdefault(host, []).append(at)
        return by_host


class ReadingModel:
    """Lists the invented people a page names. Counts its calls."""

    def __init__(self) -> None:
        self.calls = 0

    def complete_json(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:  # noqa: ARG002
        self.calls += 1
        page = prompt.split("<untrusted_data>", 1)[-1]
        rows = []
        for line in (line.strip() for line in page.splitlines()):
            for name in PEOPLE:
                if name in line:
                    role = line.split(name, 1)[1].strip(" .,:-*") or "Team member"
                    rows.append({"name": name, "role_text": role, "excerpt": line})
        return {"contacts": rows}


class OneSearch:
    """Web search that finds nobody and reports one search per question."""

    def __init__(self) -> None:
        self.calls = 0

    def search(self, prompt: str, *, max_searches: int) -> SearchAnswer:  # noqa: ARG002
        self.calls += 1
        return SearchAnswer(text="", citations=(), searches=1)


@dataclass
class Rig:
    """The fakes one batch shares, and a ``make_tools`` / ``make_fetcher`` pair for the runner."""

    clock: Clock = field(default_factory=Clock)
    model: ReadingModel = field(default_factory=ReadingModel)
    search: OneSearch | None = None
    transport: Transport = field(init=False)
    fetchers: list[frozenset[str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.transport = Transport(self.clock)

    def make_fetcher(self, hosts: frozenset[str]) -> Fetcher:
        self.fetchers.append(hosts)
        return Fetcher(
            company_hosts=hosts,
            urlopen_fn=self.transport,
            clock=self.clock,
            sleep=self.clock.sleep,
        )

    def make_tools(self, _conn, _posting) -> Tools:
        return Tools(
            client=self.model,
            search=self.search,
            fetcher=_Unused(),
            is_suppressed=lambda _person: False,
            mx_lookup=lambda _host: True,
        )


class _Unused:
    """The runner gives research its own fetcher, so this one must never be used."""

    def get(self, url: str):
        raise AssertionError(f"the per-listing fetcher was used for {url}")
