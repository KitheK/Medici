"""Visit a company's team, about, careers and blog pages, within a fixed page budget."""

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


def _candidates(start: SplitResult) -> list[str]:
    urls = [start._replace(path=path, query="", fragment="") for path in SECTION_PATHS]
    if is_crawlable_path(start.path):
        urls.insert(0, start._replace(fragment=""))
    unique: dict[tuple[str, str], str] = {}
    for url in urls:
        unique.setdefault(_path_key(url), urlunsplit(url))
    return list(unique.values())


def crawl(start_url: str, fetcher: Fetcher, *, budget: int = MAX_PAGES) -> list[Page]:
    """Return the pages found at ``start_url`` and the site's allowlisted sections.

    Every page attempted counts against ``budget``, whether or not it loads, and ``budget`` can
    only lower the cap of ``MAX_PAGES``. Pages that robots.txt blocks, that fail to load, or that
    redirect off the site or the path allowlist are left out.

    Sections are found by their usual paths, not by following links: the fetcher returns Markdown
    without link targets.
    """
    start = urlsplit(start_url)
    if start.scheme not in {"http", "https"} or not start.hostname:
        raise ValueError("start_url must be a full http or https address")

    pages: list[Page] = []
    seen: set[tuple[str, str]] = set()
    for url in _candidates(start)[: max(0, min(budget, MAX_PAGES))]:
        try:
            result = fetcher.get(url)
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
    return pages
