"""Fetch a company's icon from the company's own site, or the image server that site names.

For each address: the home page, then the icons it names, those in its web app manifest, the logo
in its structured data, and the two usual places, until one really measures 128 pixels. Else the
largest is taken. A guessed address is left after its home page unless that names
the company. The company's page on a job board is read only for the address of its site.
robots.txt, public addresses, one request a second for each host and the size limits hold as for
every page Medici reads. Google's icon address is closed to programs by its robots.txt.
"""

from __future__ import annotations

import html
import json
import re
import threading
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request

from medici.fetch.connect import checked_opener
from medici.fetch.ratelimit import limiter_for, site_key
from medici.fetch.robots import REDIRECT_CODES, USER_AGENT, RobotsCache
from medici.logos.board import website_in
from medici.logos.domains import Site, names, site_of
from medici.logos.images import MAX_IMAGE, about_square, image_type, sharpness

_MAX_PAGE = 512 * 1024  # the icons are named at the start of a page
_MAX_BOARD = 3 * 1024 * 1024  # Lever puts the link after all the jobs
_MAX_DATA = 10  # blocks of structured data on a page
_MAX_ENTRIES = 2_000  # in all of them
_MAX_REDIRECTS = 3
LARGE = 128  # pixels, really measured: enough, so the search stops
_MAX_IMAGES = 8  # of one site, whatever its page names
_MAX_ICONS = 3  # of them, those the page links as its icon
_MAX_OTHER = 2  # and from the manifest, and from the structured data
_TIMEOUT = 10
_BUSY = frozenset({429, 503})
_DRAWING = 10_000  # an SVG is sharp at any size, so it comes first
_MAX_TITLE = 500  # characters
_ONLY_JOBS = (".jobs", ".careers")  # nobody works or gets mail at such a site
_COPYRIGHT = re.compile(r"©|\(c\)|copyright", re.IGNORECASE)
_OWNER = re.compile(
    r"(?:(?:©|\(c\)|copyright) ?)*(?:\d{4}(?: ?[-–] ?\d{4})?)?[ ,]*([^<>|©.]{2,80})(?!\.\w)",
    re.IGNORECASE,
)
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
    manifest: str | None = None
    data: list[str] = field(default_factory=list)  # blocks of structured data, as text


class _Head(HTMLParser):
    """The names a page gives itself, and its icons."""

    def __init__(self, address: str) -> None:
        super().__init__(convert_charrefs=True)
        self.home = _Home(address)
        self._base = address
        self._title: list[str] | None = None  # the text of the one being read
        self._in_data = False
        self._drawing = False  # an <svg> names its parts with <title> too

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = {name: value or "" for name, value in attrs}
        if tag == "script":
            self._in_data = given.get("type", "").lower().startswith("application/ld+json")
            if self._in_data:
                self.home.data.append("")
        elif tag == "svg":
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
        if self._in_data:
            self.home.data[-1] += data
        elif self._title is not None:
            self._title.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._in_data = False
        elif tag == "svg":
            self._drawing = False
        elif tag == "title" and self._title is not None:
            # Runs of spaces are closed up: the pattern below would try every way to split them.
            title = " ".join("".join(self._title).split())[:_MAX_TITLE]
            if not _FOR_SALE.search(title):
                # "Oakmoss | Careers": each part may be the name.
                self.home.names += re.split(r"\s+[-–—|·•:]\s+|\s*[|:]\s+", title)
            self._title = None

    def _icon(self, given: dict[str, str]) -> None:
        kinds = set(given.get("rel", "").lower().split())
        touch = bool(kinds & {"apple-touch-icon", "apple-touch-icon-precomposed"})
        address = _joined(self._base, given.get("href", ""))
        if "manifest" in kinds:
            self.home.manifest = address
        if not (touch or "icon" in kinds) or address is None:
            return
        if urlsplit(address).path.lower().endswith(".svg"):
            self.home.icons.append((_DRAWING, address))
            return
        self.home.icons.append((_largest(given.get("sizes")) or (180 if touch else 32), address))


def _owner(text: str) -> str | None:
    """The name in the copyright line, the last such line: the first may be a script's."""
    marks = [mark.start() for mark in _COPYRIGHT.finditer(text)]
    for start in reversed(marks[-5:]):
        line = " ".join(re.sub(r"<[^<>]{0,300}>", " ", text[start : start + 600]).split())
        found = _OWNER.match(line)
        if found:
            return re.sub(r"\ball rights.*", "", found[1], flags=re.IGNORECASE).strip()
    return None


def _largest(sizes: object) -> int:
    """The largest of "32x32 192x192", or 0."""
    found = re.findall(r"(\d{1,4})x\d", sizes.lower()) if isinstance(sizes, str) else []
    return max(map(int, found), default=0)


def _manifest_icons(body: bytes, address: str) -> list[tuple[int, str]]:
    try:
        icons = json.loads(body.decode("utf-8-sig"))["icons"]
        given = [icon for icon in icons if isinstance(icon, dict)]
    except (ValueError, KeyError, TypeError, RecursionError):
        return []
    found = []
    for icon in given:
        where = _joined(address, icon["src"]) if isinstance(icon.get("src"), str) else None
        if where and icon.get("purpose") != "monochrome":
            drawing = urlsplit(where).path.lower().endswith(".svg")
            found.append((_DRAWING if drawing else _largest(icon.get("sizes")), where))
    return found


def _is_about(entry: dict[str, Any], home: _Home, site: Site, company: str) -> bool:
    """Whether an entry describes the company. Its name decides. Without one, its address has to be
    the home page: a partner or a brand may have a page on the company's site."""
    said = [entry.get(key) for key in ("name", "legalName", "alternateName")]
    said = [name for name in said if isinstance(name, str) and name.strip()]
    if said:
        return any(names(company, site, name) for name in said)
    address = entry.get("url")
    return (
        isinstance(address, str)
        and _same_site(home.address, address)
        and urlsplit(address).path in {"", "/", urlsplit(home.address).path}
    )


def _data_logos(home: _Home, site: Site, company: str) -> list[str]:
    """The logos that structured data gives for the company itself. Such data also describes
    partners and customers."""
    found: list[str] = []
    left: list[Any] = []
    for block in home.data[:_MAX_DATA]:
        try:
            left.append(json.loads(block, strict=False))
        except (ValueError, RecursionError):
            continue
    seen = 0
    while left and seen < _MAX_ENTRIES:
        seen += 1
        entry = left.pop(0)
        if isinstance(entry, list):
            left += entry[:_MAX_ENTRIES]
        if not isinstance(entry, dict):
            continue
        left += [value for value in entry.values() if isinstance(value, dict | list)]
        if _is_about(entry, home, site, company):
            logos = entry.get("logo")
            for logo in logos if isinstance(logos, list) else [logos]:
                if isinstance(logo, dict):
                    logo = logo.get("url") or logo.get("contentUrl")
                address = _joined(home.address, logo) if isinstance(logo, str) else None
                if address:
                    found.append(address)
    return found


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


def _public(address: str) -> bool:
    """Whether an icon may be fetched from here: many sites keep theirs on an image server. Never
    from LinkedIn, a hiring site or an address on a private network."""
    try:
        parts = urlsplit(address)
        plain = parts.netloc.lower() == (parts.hostname or "")  # no password and no port
        return parts.scheme == "https" and plain and site_of(address) is not None
    except ValueError:
        return False


def _host(address: str) -> str:
    return (urlsplit(address).hostname or "").lower()


def _named(home: _Home | None, site: Site, company: str) -> bool:
    return home is not None and any(names(company, site, name) for name in home.names)


class Sites:
    """Several threads may search at the same time. Each site is asked by one of them at a time.

    ``urlopen_fn``, ``clock`` and ``sleep`` replace the network and the waiting, for tests.
    """

    def __init__(
        self,
        *,
        urlopen_fn: Callable[..., Any] | None = None,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self.open = urlopen_fn or checked_opener().open  # follows no redirect
        self._limiter = limiter_for(clock, sleep)
        self.robots = RobotsCache(may_redirect=_same_site)
        self.without_rules: set[str] = set()  # hosts whose robots.txt could not be read
        self._turns: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    def turn(self, address: str) -> threading.Lock:
        """Held while a site is asked anything, so that its requests follow one another."""
        site = site_key(_host(address))
        with self._guard:
            return self._turns.setdefault(site, threading.Lock())

    def wait(self, host: str) -> None:
        self._limiter.wait(host)

    def find(
        self, company: str, sites: Sequence[Site], *, still_listed: Callable[[], bool]
    ) -> tuple[str, bytes]:
        """The domain and its logo, or one of the exceptions above."""
        answered = failed = own_failed = False
        left = list(sites)
        while left:
            site = left.pop(0)
            if not still_listed():
                raise Gone
            search = _Search(self)
            if site.board:
                own = search.website(site.domain, company)
                if own:
                    # The employer says which site is its own. Any other could be another company's.
                    left = [Site(own, trusted=True)]
            else:
                image = search.logo(site, company)
                if image is not None:
                    return site.domain, image
            answered |= search.answered
            failed |= search.failed
            own_failed |= search.busy or (search.failed and site.trusted)
            if site.board and search.failed:
                break
        # Most guesses do not exist, which looks like a failure: it counts only when none answered.
        raise Later if own_failed or (failed and not answered) else NoLogo

    def website(self, company: str, sites: Sequence[Site]) -> str | None:
        """The domain of the company, or None. Stricter than for a logo: a guess never counts."""
        for site in sites:
            search = _Search(self)
            if site.board:
                own = search.website(site.domain, company)
                if search.unread:  # any other could be another company's
                    return None
                if own and not own.endswith(_ONLY_JOBS):
                    return own
            elif site.guessed or site.domain.endswith(_ONLY_JOBS):
                continue
            elif site.trusted or search.names(site, company):
                return site.domain
        return None


class _Search:
    """What one thread asks one site, and whether the site answered."""

    def __init__(self, web: Sites) -> None:
        self._web = web
        self.failed = self.answered = False
        self.busy = False  # so it exists
        self.unread = False  # its job board gave no page, for whatever reason
        self.broken = False  # a fault of its own, or an answer that was cut off

    def website(self, board: str, company: str) -> str | None:
        _address, body = self._get(board, _MAX_BOARD, whole=False)
        self.unread = body is None
        if body is None and self.broken:
            self.failed = True  # it is there, so its answer is worth waiting for
        return website_in(body.decode("utf-8", "replace"), company) if body else None

    def names(self, site: Site, company: str) -> bool:
        """Whether its home page says that it is the company's."""
        return _named(self._home(site.domain), site, company)

    def logo(self, site: Site, company: str) -> bytes | None:
        home = self._home(site.domain)
        if not site.trusted and not _named(home, site, company):
            return None
        return self._icon(home or _Home(f"https://{site.domain}/"), site, company)

    def _home(self, domain: str) -> _Home | None:
        address, body = self._get(f"https://{domain}/", _MAX_PAGE, whole=False)
        if body is None:
            return None
        text = body.decode("utf-8", errors="replace")
        head = _Head(address)
        head.feed(text)
        head.home.names += filter(None, [_owner(html.unescape(text))])
        return head.home

    def _icon(self, home: _Home, site: Site, company: str) -> bytes | None:
        """The first image that measures enough, or else the largest."""
        best, most = None, 0
        for number, (address, must_be_square) in enumerate(self._places(home, site, company)):
            if number == _MAX_IMAGES:
                break
            _address, body = self._get(address, MAX_IMAGE)
            if body is None or image_type(body) is None:
                continue
            if must_be_square and not about_square(body):
                continue
            pixels = sharpness(body) or _DRAWING
            if pixels > most:
                best, most = body, pixels
            if most >= LARGE:
                break
        return best

    def _places(self, home: _Home, site: Site, company: str) -> Iterator[tuple[str, bool]]:
        """Where an icon may be, best first, and whether it has to be square. A page's word on the
        size only decides the order. Each place is looked at only when those before were small."""
        seen: set[str] = set()

        def fresh(addresses: Iterable[str], most: int) -> Iterator[str]:
            new = [a for a in dict.fromkeys(addresses) if a not in seen and _public(a)][:most]
            seen.update(new)
            yield from new

        def by_size(icons: list[tuple[int, str]]) -> list[str]:
            return [address for _size, address in sorted(icons, key=lambda icon: -icon[0])]

        for address in fresh(by_size(home.icons), _MAX_ICONS):
            yield address, False
        for address in fresh(by_size(self._in_manifest(home)), _MAX_OTHER):
            yield address, False
        for address in fresh(_data_logos(home, site, company), _MAX_OTHER):
            yield address, True
        usual = ("/apple-touch-icon.png", "/favicon.ico")  # phones and browsers look here too
        for address in fresh((urljoin(home.address, path) for path in usual), len(usual)):
            yield address, False

    def _in_manifest(self, home: _Home) -> list[tuple[int, str]]:
        """Its icons, but only where the page itself led: its own site, or a host it named."""
        if not home.manifest or not _public(home.manifest):
            return []
        address, body = self._get(home.manifest, _MAX_PAGE)
        hosts = {_host(where) for where in (home.manifest, *(icon[1] for icon in home.icons))}
        return [
            icon
            for icon in (_manifest_icons(body, address) if body else [])
            if _public(icon[1]) and (_same_site(home.address, icon[1]) or _host(icon[1]) in hosts)
        ]

    def _get(self, address: str, limit: int, *, whole: bool = True) -> tuple[str, bytes | None]:
        """Where the answer came from, and its body, or None when there is none to use."""
        for _hop in range(_MAX_REDIRECTS + 1):
            try:
                with self._web.turn(address):
                    if not self._may_ask(address):
                        return address, None
                    self._web.wait(_host(address))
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
                self.broken = True
                return address, None  # its message could quote the company
            if not whole:
                return address, body[:limit]
            complete = len(body) <= limit and (length is None or length == str(len(body)))
            return address, body if complete else None
        return address, None

    def _may_ask(self, address: str) -> bool:
        """What robots.txt says. When it could not be read, no: but that is no answer."""
        allowed = self._web.robots.can_fetch(
            address, urlopen_fn=self._open_rules, before_fetch=self._web.wait
        )
        if not allowed and _host(address) in self._web.without_rules:
            self.failed = True
        return allowed

    def _open_rules(self, request: Request, timeout: int) -> Any:
        host = _host(request.full_url)
        try:
            response = self._open(request, timeout)
        except HTTPError as error:
            if error.code >= 500:
                self._web.without_rules.add(host)
            raise
        except Exception:
            self._web.without_rules.add(host)
            raise
        self._web.without_rules.discard(host)
        return response

    def _open(self, request: Request, timeout: int) -> Any:
        try:
            response = self._web.open(request, timeout=timeout)
        except HTTPError as error:
            if error.code in _BUSY:
                self.failed = self.busy = True
            else:
                self.answered = True
                self.broken |= error.code >= 500
            raise
        except Exception:
            self.failed = True
            raise
        self.answered = True
        return response


def _read(response: Any, limit: int) -> bytes:
    body = b""
    while len(body) < limit and (chunk := response.read(limit - len(body))):
        body += chunk
    return body
