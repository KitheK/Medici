"""Fetch a company's icon from the company's own site, and from nowhere else.

For each address: the home page, then its largest icon, then
``/favicon.ico``. A guessed address is left after its home page unless that names the company.
robots.txt, public addresses, one request a second for each host and the size limits hold as for
every page Medici reads. Google's icon address is closed to programs by its robots.txt.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request

from medici.fetch.connect import checked_opener
from medici.fetch.ratelimit import RateLimiter
from medici.fetch.robots import REDIRECT_CODES, USER_AGENT, RobotsCache
from medici.logos.domains import Site, same_company, site_of
from medici.logos.images import MAX_IMAGE, image_type

_MAX_PAGE = 512 * 1024  # the icons are named at the start of a page
_MAX_REDIRECTS = 3
_MAX_ICONS = 3
_TIMEOUT = 10
_BUSY = frozenset({429, 503})
_FOR_SALE = re.compile(r"\bfor sale\b|\bparked\b|\bbuy this domain\b", re.IGNORECASE)


class NoLogo(Exception):
    """The sites answered, and there is none to show."""

    def __init__(self) -> None:
        super().__init__("no logo for this company")


class Later(Exception):
    """A site could not be reached, or was busy. It may be this computer that is offline."""

    def __init__(self) -> None:
        super().__init__("a site could not be reached")


class Gone(Exception):
    """No live listing names the company any more, so nothing was asked."""


@dataclass
class _Home:
    address: str
    names: list[str] = field(default_factory=list)
    icons: list[tuple[int, str]] = field(default_factory=list)  # size in pixels, address


class _Head(HTMLParser):
    """The names a page gives itself, and its icons."""

    def __init__(self, address: str) -> None:
        super().__init__(convert_charrefs=True)
        self.home = _Home(address)
        self._base = address
        self._title: list[str] | None = None  # the text of the one being read
        self._drawing = False  # an <svg> names its parts with <title> too

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = {name: value or "" for name, value in attrs}
        if tag == "svg":
            self._drawing = True
        elif tag == "title" and not self._drawing:
            self._title = []
        elif tag == "base" and given.get("href"):
            self._base = _joined(self._base, given["href"]) or self._base
        elif tag == "meta":
            what = (given.get("property") or given.get("name") or "").lower()
            if what in {"og:site_name", "application-name"}:
                self.home.names.append(given.get("content", ""))
        elif tag == "link":
            self._icon(given)

    def handle_data(self, data: str) -> None:
        if self._title is not None:
            self._title.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "svg":
            self._drawing = False
        elif tag == "title" and self._title is not None:
            title = "".join(self._title).strip()
            if not _FOR_SALE.search(title):
                # "Oakmoss | Careers": each part may be the name.
                self.home.names += re.split(r"\s+[-–—|·•:]\s+|\s*[|:]\s+", title)
            self._title = None

    def _icon(self, given: dict[str, str]) -> None:
        kinds = set(given.get("rel", "").lower().split())
        touch = bool(kinds & {"apple-touch-icon", "apple-touch-icon-precomposed"})
        address = _joined(self._base, given.get("href", ""))
        if not (touch or "icon" in kinds) or address is None:
            return
        if urlsplit(address).path.lower().endswith(".svg"):
            return
        sizes = [int(size) for size in re.findall(r"(\d{1,4})x\d", given.get("sizes", "").lower())]
        self.home.icons.append((max(sizes, default=180 if touch else 32), address))


def _joined(base: str, href: str, *, secure: bool = False) -> str | None:
    """The address, only over https. ``secure`` asks an http one over https instead."""
    try:
        address = urljoin(base, href.strip())
        if secure:
            address = re.sub(r"^http:", "https:", address)
        return address if urlsplit(address).scheme == "https" else None
    except ValueError:
        return None


def _same_site(one: str, other: str) -> bool:
    """Both https, and on one company's domain."""
    try:
        parts = urlsplit(other)
        return (
            parts.scheme == "https"
            and parts.port in {None, 443}
            and (site_of(other) is not None and site_of(one) == site_of(other))
        )
    except ValueError:
        return False


class Sites:
    """``urlopen_fn``, ``clock`` and ``sleep`` replace the network and the waiting, for tests."""

    def __init__(
        self,
        *,
        urlopen_fn: Callable[..., Any] | None = None,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self._open_url = urlopen_fn or checked_opener().open  # follows no redirect
        self._limiter = RateLimiter(clock=clock, sleep=sleep)
        self._robots = RobotsCache(may_redirect=_same_site)
        self._failed = self._answered = False  # by the site being asked

    def find(
        self, company: str, sites: Sequence[Site], *, still_listed: Callable[[], bool]
    ) -> tuple[str, bytes]:
        """The domain and its logo, or one of the exceptions above."""
        answered = failed = own_failed = False
        for site in sites:
            if not still_listed():
                raise Gone
            self._failed = self._answered = False
            image = self._from(site, company)
            if image is not None:
                return site.domain, image
            answered |= self._answered
            failed |= self._failed
            own_failed |= self._failed and site.trusted
        # Most guesses do not exist, which looks like a failure: it counts only when none answered.
        raise Later if own_failed or (failed and not answered) else NoLogo

    def _from(self, site: Site, company: str) -> bytes | None:
        home = self._home(site.domain)
        named = home and any(same_company(company, name) for name in home.names)
        if not site.trusted and not named:
            return None
        return self._icon(home or _Home(f"https://{site.domain}/"))

    def _home(self, domain: str) -> _Home | None:
        address, body = self._get(f"https://{domain}/", _MAX_PAGE, whole=False)
        if body is None:
            return None
        head = _Head(address)
        head.feed(body.decode("utf-8", errors="replace"))
        return head.home

    def _icon(self, home: _Home) -> bytes | None:
        wanted = sorted(dict.fromkeys(home.icons), key=lambda icon: -icon[0])
        own = [address for _size, address in wanted if _same_site(home.address, address)]
        for address in [*own[:_MAX_ICONS], urljoin(home.address, "/favicon.ico")]:
            _address, body = self._get(address, MAX_IMAGE)
            if body is not None and image_type(body) is not None:
                return body
        return None

    def _get(self, address: str, limit: int, *, whole: bool = True) -> tuple[str, bytes | None]:
        """Where the answer came from, and its body, or None when there is none to use."""
        for _hop in range(_MAX_REDIRECTS + 1):
            try:
                if not self._robots.can_fetch(
                    address, urlopen_fn=self._open, before_fetch=self._limiter.wait
                ):
                    return address, None
            except Exception:
                return address, None  # such as a name that leads to a private address
            self._limiter.wait(urlsplit(address).netloc)
            try:
                request = Request(address, headers={"User-Agent": USER_AGENT})
                with self._open(request, timeout=_TIMEOUT) as response:
                    body = _read(response, limit + 1)
                    length = response.headers.get("Content-Length")
            except HTTPError as error:
                error.close()
                target = _joined(address, error.headers.get("Location") or "", secure=True)
                if error.code not in REDIRECT_CODES or not target:
                    return address, None
                if not _same_site(address, target):
                    return address, None
                address = target
                continue
            except Exception:
                return address, None  # its message could quote the company
            if not whole:
                return address, body[:limit]
            complete = len(body) <= limit and (length is None or length == str(len(body)))
            return address, body if complete else None
        return address, None

    def _open(self, request: Request, timeout: int) -> Any:
        try:
            response = self._open_url(request, timeout=timeout)
        except HTTPError as error:
            if error.code in _BUSY:
                self._failed = True
            else:
                self._answered = True
            raise
        except Exception:
            self._failed = True
            raise
        self._answered = True
        return response


def _read(response: Any, limit: int) -> bytes:
    body = b""
    while len(body) < limit and (chunk := response.read(limit - len(body))):
        body += chunk
    return body
