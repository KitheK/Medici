"""The small HTTPS reader given to the sources.

``medici.fetch.Fetcher`` turns pages into Markdown, which would spoil the JSON these feeds return,
so this one hands back the text as it came. It follows the same rules: a fixed list of hosts,
robots.txt (moved only within those hosts), and at most one request per second per host.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from medici.fetch.allowlist import NotAllowed
from medici.fetch.ratelimit import RateLimiter
from medici.fetch.robots import USER_AGENT, RobotsCache

SOURCE_HOSTS = frozenset(
    {
        "raw.githubusercontent.com",
        "boards-api.greenhouse.io",
        "api.lever.co",
        "api.eu.lever.co",
        "api.ashbyhq.com",
    }
)
MAX_BYTES = 64 * 1024 * 1024  # the SimplifyJobs file holds a whole season of postings
TIMEOUT_SECONDS = 30


class ResponseTooLarge(Exception):
    """Raised when an answer is larger than any real feed."""


class _NoRedirects(HTTPRedirectHandler):
    """A redirect could lead off the list of hosts, so it is reported as an error."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class HttpsReader:
    def __init__(
        self,
        hosts: frozenset[str] = SOURCE_HOSTS,
        *,
        limiter: RateLimiter | None = None,
        urlopen: Callable[..., Any] | None = None,
        max_bytes: int = MAX_BYTES,
    ) -> None:
        self._hosts = hosts
        self._limiter = limiter or RateLimiter()
        self._urlopen = urlopen or build_opener(_NoRedirects).open
        self._max_bytes = max_bytes
        self._robots = RobotsCache(may_redirect=lambda _from, to: self._allowed(to))

    def _allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        return parts.scheme == "https" and parts.netloc in self._hosts

    def __call__(self, url: str) -> str:
        parts = urlsplit(url)
        if not self._allowed(url):
            raise NotAllowed("not one of the listing sources")
        if not self._robots.can_fetch(
            url, urlopen_fn=self._urlopen, before_fetch=self._limiter.wait
        ):
            raise PermissionError("robots.txt does not allow this address")
        self._limiter.wait(parts.netloc)
        request = Request(url, headers={"User-Agent": USER_AGENT})
        with self._urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            body = response.read(self._max_bytes + 1)
        if len(body) > self._max_bytes:
            raise ResponseTooLarge(self._max_bytes)
        return body.decode("utf-8", errors="replace")
