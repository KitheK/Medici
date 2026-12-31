"""Open the page of each listing that came without a description, once, and take it from there."""

from __future__ import annotations

import re
import sqlite3
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from io import BytesIO
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import Request

from medici.fetch.allowlist import NotAllowed, company_host
from medici.fetch.connect import checked_opener
from medici.fetch.ratelimit import limiter_for, site_key
from medici.fetch.robots import REDIRECT_CODES, USER_AGENT, RobotsCache
from medici.listings.models import RawListing
from medici.listings.optouts import OptOuts
from medici.listings.store import list_live
from medici.sources.postings.page import description_in

MAX_PAGES = 300  # in one refresh
MAX_BYTES = 5 * 1024 * 1024
_MAX_ROBOTS = 512 * 1024  # as much as search engines read
_MAX_REDIRECTS = 3
_TIMEOUT = 20
_AT_ONCE = 8  # sites, never two requests to one
_BUSY = frozenset({429, 503})
_PAUSE = 60.0  # seconds to leave a busy site alone, unless it says how long
_LONGEST_PAUSE = 120.0
_TIMES_BUSY = 3  # then it is left until the next refresh

# Nothing but the listing's number: it goes when the listing goes.
_DDL = """
CREATE TABLE IF NOT EXISTS postings_without_description (
    listing_id INTEGER PRIMARY KEY REFERENCES listings (id) ON DELETE CASCADE
)
"""


class Later(Exception):
    """The page could not be reached. Worth another try at the next refresh."""


class Busy(Later):
    """The site asked for fewer requests."""


def fetch_descriptions(
    conn: sqlite3.Connection, new_reader: Callable[[], PostingReader], *, now: datetime
) -> list[RawListing]:
    """The live listings that had no description, with the one from their page.

    Adding them again fills the gap. ``new_reader`` gives each site its own reader.
    """
    conn.execute(_DDL)
    if not OptOuts.load(conn).can_tell:
        return []  # a text that cannot be checked is not kept, so nobody is visited for it
    empty = {row[0] for row in conn.execute("SELECT * FROM postings_without_description")}
    # Blank, unlike NULL, means that it named someone who asked to be left out. It stays blank.
    empty |= {row[0] for row in conn.execute("SELECT id FROM listings WHERE description = ''")}
    sites: dict[str, list[tuple[int, RawListing]]] = {}
    missing = [
        (listing.id, listing.raw)
        for listing in list_live(conn, now=now)
        if not listing.raw.description
        and listing.raw.source != "pasted"
        and listing.id not in empty
        and may_open(listing.raw.url)
    ]
    for number, raw in missing[:MAX_PAGES]:
        sites.setdefault(_site(raw.url), []).append((number, raw))

    found: list[RawListing] = []
    with ThreadPoolExecutor(_AT_ONCE) as pool:
        for answers in pool.map(lambda rows: _read_site(new_reader(), rows), sites.values()):
            for number, raw, text in answers:
                if text:
                    found.append(replace(raw, description=text))
                else:
                    empty.add(number)
    with conn:
        conn.executemany(
            # A listing may have gone while its page was read.
            "INSERT OR IGNORE INTO postings_without_description"
            " SELECT id FROM listings WHERE id = ?",
            [(number,) for number in empty],
        )
    return found


def _read_site(
    reader: PostingReader, rows: list[tuple[int, RawListing]]
) -> list[tuple[int, RawListing, str | None]]:
    answers = []
    for number, raw in rows:
        try:
            answers.append((number, raw, reader.description(raw.url)))
        except Busy:
            break
        except Later:
            continue
        except Exception:  # noqa: BLE001 - one bad page must not cost the others theirs
            answers.append((number, raw, None))
    return answers


def may_open(url: str) -> bool:
    """An https address on a public name, without a password or a port of its own."""
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        return parts.scheme == "https" and parts.netloc.lower() == company_host(host)
    except (NotAllowed, ValueError):
        return False


def _same_host(url: str, other: str) -> bool:
    return may_open(other) and urlsplit(url).netloc == urlsplit(other).netloc


def _site(url: str) -> str:
    """The last two parts of the name, which all customers of a hiring service share."""
    return site_key(urlsplit(url).hostname or "")


def _public_json(url: str) -> str:
    """BambooHR's page is empty until its script has run. The script asks this address."""
    found = re.match(r"(https://[\w-]+\.bamboohr\.com/careers/\d+)(?:/|\?|$)", url)
    return f"{found[1]}/detail" if found else url


class PostingReader:
    """Reads the pages of one site. The arguments replace the network and the waiting, for tests."""

    def __init__(
        self,
        *,
        urlopen_fn: Callable[..., Any] | None = None,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self._open = urlopen_fn or checked_opener().open  # follows no redirect
        self._down: set[str] = set()  # hosts whose robots.txt could not be read
        self._sleep = sleep or time.sleep
        self._limiter = limiter_for(clock, sleep)
        self._robots = RobotsCache(may_redirect=_same_host)
        self._times_busy = 0
        self._pause: float | None = None  # what the last busy answer asked for

    def _wait(self, host: str) -> None:
        self._limiter.wait(host)

    def description(self, url: str) -> str | None:
        """The description, None when there is none to have, or ``Later``."""
        while True:
            try:
                page = self._get(_public_json(_ascii(url)))
                return description_in(page) if page else None
            except Busy:
                self._leave_alone()

    def _leave_alone(self) -> None:
        self._times_busy += 1
        pause, self._pause = self._pause or _PAUSE, None
        if self._times_busy >= _TIMES_BUSY or pause > _LONGEST_PAUSE:
            raise Busy
        self._robots = RobotsCache(may_redirect=_same_host)  # it may not have given its rules
        self._sleep(pause)

    def _open_robots(self, request: Request, timeout: int) -> Any:
        try:
            with closing(self._open(request, timeout=timeout)) as response:
                return BytesIO(response.read(_MAX_ROBOTS))
        except HTTPError as error:
            if error.code in _BUSY:
                self._note_pause(error)
            elif error.code >= 500:
                self._down.add(request.host)
            raise
        except Exception as error:
            self._down.add(request.host)
            raise OSError("robots.txt could not be read") from error  # as RobotsCache expects

    def _note_pause(self, error: HTTPError) -> None:
        said = (error.headers.get("Retry-After") or "").strip()
        self._pause = _PAUSE
        if said.isascii() and said.isdigit():
            self._pause = float(said) or _PAUSE
        elif said:
            try:
                until = parsedate_to_datetime(said)
                self._pause = max(1.0, (until - datetime.now(UTC)).total_seconds())
            except (TypeError, ValueError):
                pass  # not a date either

    def _get(self, url: str) -> str | None:
        host = urlsplit(url).netloc
        for _hop in range(_MAX_REDIRECTS + 1):
            allowed = self._robots.can_fetch(
                url, urlopen_fn=self._open_robots, before_fetch=self._wait
            )
            if self._pause is not None:
                raise Busy
            if not allowed:
                if host in self._down:
                    raise Later
                return None
            self._wait(host)
            try:
                request = Request(url, headers={"User-Agent": USER_AGENT})
                with closing(self._open(request, timeout=_TIMEOUT)) as response:
                    body = response.read(MAX_BYTES + 1)
            except HTTPError as error:
                error.close()
                if error.code in _BUSY:
                    self._note_pause(error)
                    raise Busy from None
                if error.code >= 500:
                    raise Later from None
                target = error.headers.get("Location") if error.code in REDIRECT_CODES else None
                moved = _ascii(urljoin(url, target)) if target else ""
                # Many sites answer with an http address of their own. It is asked over https.
                moved = re.sub(r"^http:", "https:", moved)
                if not _same_host(url, moved):
                    return None
                url = moved
            except NotAllowed:
                return None
            except Exception:  # noqa: BLE001 - its message could quote the address
                raise Later from None
            else:
                return body.decode("utf-8", "replace") if len(body) <= MAX_BYTES else None
        return None


def _ascii(url: str) -> str:
    """The address with accents and spaces escaped, also when its bytes were read as Latin-1."""
    try:
        url = url.encode("latin-1").decode("utf-8")
    except UnicodeError:
        pass
    return quote(url, safe="%/:=&?~#+!$,;'@()*[]")
