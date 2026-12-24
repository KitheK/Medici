"""Public fetch API."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Literal
from urllib.error import HTTPError
from urllib.parse import urljoin, urlparse
from urllib.request import Request

from medici.fetch.allowlist import (
    ALLOWED_SUFFIXES,
    FIXTURE_HOSTS,
    NotAllowed,
    assert_allowed,
)
from medici.fetch.connect import Connect, Resolve, checked_opener
from medici.fetch.html import html_to_markdown
from medici.fetch.ratelimit import RateLimiter
from medici.fetch.robots import REDIRECT_CODES, USER_AGENT, RobotsCache

MAX_REDIRECT_HOPS = 3
MAX_RESPONSE_BYTES = 2 * 1024 * 1024


class ResponseTooLarge(Exception):
    """Raised when a response body exceeds the configured cap."""


class TooManyRedirects(Exception):
    """Raised when a redirect chain exceeds the hop limit."""


@dataclass(frozen=True)
class Page:
    markdown: str
    url: str
    fetched_at: float


@dataclass(frozen=True)
class Skipped:
    reason: Literal["robots"]
    url: str


def _read_limited(resp, limit: int = MAX_RESPONSE_BYTES) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = resp.read(min(65536, limit - total + 1))
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise ResponseTooLarge(limit)
        chunks.append(chunk)
    return b"".join(chunks)


class Fetcher:
    """Reads pages from the hosts it was given, and only at public addresses.

    Build one for a company with ``medici.fetch.company_fetcher``. ``allow_fixture_hosts`` is for
    the invented site on this computer (tests and ``--demo``): it opens loopback addresses, to
    ``localhost`` and the reserved ``example.test`` names only, never to a company host.
    ``resolve`` looks names up and ``connect`` opens a connection to an address already checked;
    ``urlopen_fn`` replaces the network, and its checks, altogether. All three are for tests.
    """

    def __init__(
        self,
        *,
        company_hosts: frozenset[str] = frozenset(),
        allow_fixture_hosts: bool = False,
        clock=None,
        sleep=None,
        urlopen_fn=None,
        resolve: Resolve | None = None,
        connect: Connect | None = None,
    ) -> None:
        self._company_hosts = company_hosts
        self._allow_fixture_hosts = allow_fixture_hosts
        self._limiter = RateLimiter(clock=clock, sleep=sleep)
        self._robots = RobotsCache(may_redirect=self._robots_may_redirect)
        if urlopen_fn is None:
            urlopen_fn = checked_opener(
                resolve=resolve, connect=connect, may_use_loopback=self._is_fixture_name
            ).open
        self._urlopen = urlopen_fn

    def _is_fixture_name(self, host: str) -> bool:
        name = host.lower()
        return self._allow_fixture_hosts and (
            name in FIXTURE_HOSTS or name.endswith(ALLOWED_SUFFIXES)
        )

    def _open(self, req: Request, timeout: int = 30):
        return self._urlopen(req, timeout=timeout)

    def _robots_urlopen(self, req: Request, timeout: int = 15):
        return self._open(req, timeout=timeout)

    def _robots_may_redirect(self, from_url: str, to_url: str) -> bool:
        """Follow robots.txt within one site, or to a host the caller named, and nowhere else."""
        try:
            assert_allowed(
                to_url,
                company_hosts=self._company_hosts,
                allow_fixture_hosts=self._allow_fixture_hosts,
            )
        except NotAllowed:
            return False
        host = urlparse(to_url).hostname or ""
        origin = urlparse(from_url).hostname or ""
        same_site = host.removeprefix("www.") == origin.removeprefix("www.")
        return same_site or host in self._company_hosts

    def get(self, url: str) -> Page | Skipped:
        """Fetch a URL when allowed, or return Skipped when robots rules block it."""
        current = url
        for hop in range(MAX_REDIRECT_HOPS + 1):
            assert_allowed(
                current,
                company_hosts=self._company_hosts,
                allow_fixture_hosts=self._allow_fixture_hosts,
            )
            if not self._robots.can_fetch(
                current,
                urlopen_fn=self._robots_urlopen,
                before_fetch=self._limiter.wait,
            ):
                return Skipped(reason="robots", url=current)
            host = urlparse(current).netloc
            self._limiter.wait(host)
            req = Request(current, headers={"User-Agent": USER_AGENT})
            try:
                resp = self._open(req)
            except HTTPError as err:
                if err.code not in REDIRECT_CODES:
                    raise
                if hop >= MAX_REDIRECT_HOPS:
                    raise TooManyRedirects(current) from err
                location = err.headers.get("Location")
                if not location:
                    raise
                current = urljoin(err.geturl() or current, location)
                continue
            with resp:
                final_url = resp.geturl()
                charset = resp.headers.get_content_charset() or "utf-8"
                html = _read_limited(resp).decode(charset, errors="replace")
            return Page(
                markdown=html_to_markdown(html),
                url=final_url,
                fetched_at=time.time(),
            )
        raise TooManyRedirects(url)
