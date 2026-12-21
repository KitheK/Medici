"""robots.txt checks, cached per host."""

from __future__ import annotations

import time
from collections.abc import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

USER_AGENT = "Medici/0.0.1 (respects robots.txt; job-posting research helper)"

_CACHE_TTL = 3600.0
_DISALLOW_ALL = ["User-agent: *", "Disallow: /"]
REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})
_MAX_REDIRECTS = 5  # RFC 9309 asks for at least five


def _refuse_redirect(_from_url: str, _to_url: str) -> bool:
    return False


class RobotsCache:
    """Answers robots.txt questions, loading each host's file once an hour.

    ``may_redirect(from_url, to_url)`` decides whether a redirected robots.txt is followed. A
    redirect it refuses, a loop, or a chain that is too long blocks the whole host.
    """

    def __init__(self, may_redirect: Callable[[str, str], bool] = _refuse_redirect) -> None:
        self._may_redirect = may_redirect
        self._parsers: dict[str, RobotFileParser] = {}
        self._loaded_at: dict[str, float] = {}

    def can_fetch(
        self,
        url: str,
        *,
        urlopen_fn=urlopen,
        before_fetch: Callable[[str], None] | None = None,
    ) -> bool:
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return False
        host = parsed.netloc
        parser = self._parser_for(
            host, parsed, urlopen_fn=urlopen_fn, before_fetch=before_fetch
        )
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        return parser.can_fetch(USER_AGENT, urljoin(f"{parsed.scheme}://{host}", path))

    def _parser_for(
        self,
        host: str,
        parsed,
        *,
        urlopen_fn,
        before_fetch: Callable[[str], None] | None = None,
    ) -> RobotFileParser:
        now = time.time()
        if host in self._parsers and now - self._loaded_at.get(host, 0) < _CACHE_TTL:
            return self._parsers[host]
        rp = RobotFileParser()
        rp.parse(
            self._load(
                f"{parsed.scheme}://{host}/robots.txt",
                urlopen_fn=urlopen_fn,
                before_fetch=before_fetch,
            )
        )
        self._parsers[host] = rp
        self._loaded_at[host] = now
        return rp

    def _load(
        self,
        robots_url: str,
        *,
        urlopen_fn,
        before_fetch: Callable[[str], None] | None,
    ) -> list[str]:
        """Return the lines of robots.txt, or rules that block everything when it is unclear."""
        url = robots_url
        seen: set[str] = set()
        while url not in seen and len(seen) <= _MAX_REDIRECTS:
            seen.add(url)
            if before_fetch is not None:
                before_fetch(urlparse(url).netloc)
            try:
                req = Request(url, headers={"User-Agent": USER_AGENT})
                with urlopen_fn(req, timeout=15) as resp:
                    return resp.read().decode("utf-8", errors="replace").splitlines()
            except HTTPError as err:
                if 400 <= err.code < 500:
                    return []
                location = err.headers.get("Location") if err.code in REDIRECT_CODES else None
            except (OSError, URLError):
                return _DISALLOW_ALL
            if not location:
                return _DISALLOW_ALL
            try:
                target = urljoin(url, location)
                if not self._may_redirect(robots_url, target):
                    return _DISALLOW_ALL
            except ValueError:  # malformed address
                return _DISALLOW_ALL
            url = target
        return _DISALLOW_ALL