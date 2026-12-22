"""Visit a company's team, about, careers, blog and press pages, within a fixed page budget."""

from __future__ import annotations

from http.client import HTTPException
from urllib.parse import SplitResult, urlsplit, urlunsplit

from medici.crawl.paths import SECTION_PATHS, is_crawlable_path
from medici.fetch.allowlist import NotAllowed
from medici.fetch.fetcher import Fetcher, Page, ResponseTooLarge, TooManyRedirects

MAX_PAGES = 10

# What one bad page can raise. URLError, HTTPError and timeouts are OSErrors; a malformed redirect
# is a ValueError; an unknown charset is a LookupError.
_PAGE_ERRORS = (
    OSError,
    HTTPException,
    ResponseTooLarge,
    TooManyRedirects,
    NotAllowed,
    LookupError,
    ValueError,
)


def _site(parts: SplitResult) -> tuple[str, int | None]:
    return (parts.hostname or "").removeprefix("www."), parts.port


def _path_key(parts: SplitResult) -> tuple[str, str]:
    return parts.path.rstrip("/"), parts.query


def _candidates(start: SplitResult) -> list[tuple[str | None, SplitResult]]:
    """Return each address to try with the section it belongs to, start page first."""
    sections = {path.rstrip("/"): section for section, path in SECTION_PATHS}
    found = [
        (section, start._replace(path=path, query="", fragment=""))
        for section, path in SECTION_PATHS
    ]
    if is_crawlable_path(start.path):
        found.insert(0, (sections.get(start.path.rstrip("/")), start._replace(fragment="")))
    return found


def crawl(start_url: str, fetcher: Fetcher, *, budget: int = MAX_PAGES) -> list[Page]:
    """Return the pages found at ``start_url`` and the site's allowlisted sections.

    Every page attempted counts against ``budget``, whether or not it loads, and ``budget`` can
    only lower the cap of ``MAX_PAGES``. Pages that robots.txt blocks, that fail to load, or that
    redirect off the site or the path allowlist are left out.

    Sections are found by their usual paths, not by following links: the fetcher returns Markdown
    without link targets. Other names for a section are tried only while it has not been found.
    """
    start = urlsplit(start_url)
    if start.scheme not in {"http", "https"} or not start.hostname:
        raise ValueError("start_url must be a full http or https address")

    pages: list[Page] = []
    seen: set[tuple[str, str]] = set()
    attempted: set[tuple[str, str]] = set()
    sections_found: set[str | None] = set()
    for section, address in _candidates(start):
        if len(attempted) >= min(budget, MAX_PAGES):
            break
        if section in sections_found or _path_key(address) in attempted:
            continue
        attempted.add(_path_key(address))
        try:
            result = fetcher.get(urlunsplit(address))
            if not isinstance(result, Page):
                continue
            landed = urlsplit(result.url)
            on_site = _site(landed) == _site(start)
        except _PAGE_ERRORS:
            continue
        key = _path_key(landed)
        if on_site and is_crawlable_path(landed.path) and key not in seen:
            seen.add(key)
            pages.append(result)
            if section:
                sections_found.add(section)
    return pages
