"""Canadian roles from the SimplifyJobs repository's `listings.json`."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from medici.listings.models import RawListing
from medici.sources.lists.canada import is_canadian
from medici.sources.lists.common import SourceChanged, clean_text, is_recent, posting_url

SIMPLIFY_URL = (
    "https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev"
    "/.github/scripts/listings.json"
)
LINKS_MAX_AGE = timedelta(days=400)
_NEEDED = {"company_name", "title", "url", "locations", "date_posted", "active", "is_visible"}


def fetch_simplify(get_text: Callable[[str], str], *, now: datetime) -> list[RawListing]:
    """Open Canadian roles posted in the last 14 days."""
    roles = (_read(row) for row in _rows(get_text))
    return [
        role
        for role in roles
        if role is not None and role.posted_at is not None and is_recent(role.posted_at, now)
    ]


def simplify_links(get_text: Callable[[str], str], *, now: datetime) -> dict[str, str]:
    """Posting link to company name for every role of the last 400 days, in any country.

    For finding companies, not roles: one that posted an American internship may also hire here.
    """
    links: dict[str, str] = {}
    for row in _rows(get_text):
        url, company = posting_url(row.get("url")), clean_text(row.get("company_name"))
        posted_at = _from_unix(row.get("date_posted"))
        if url and company and posted_at and is_recent(posted_at, now, max_age=LINKS_MAX_AGE):
            links[url] = company
    return links


def _rows(get_text: Callable[[str], str]) -> list[dict[str, Any]]:
    try:
        rows = json.loads(get_text(SIMPLIFY_URL))
    except json.JSONDecodeError as error:
        raise SourceChanged("Simplify's listings file is not JSON") from error
    rows = [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []
    if not any(row.keys() >= _NEEDED for row in rows):
        raise SourceChanged("Simplify's listings file has no rows Medici can read")
    return rows


def _read(row: dict[str, Any]) -> RawListing | None:
    if row.get("active") is not True or row.get("is_visible") is not True:
        return None
    places = row.get("locations")
    if not isinstance(places, list):
        return None
    locations = tuple(text for place in places if (text := clean_text(place)))
    if not any(is_canadian(place) for place in locations):
        return None
    company, title = clean_text(row.get("company_name")), clean_text(row.get("title"))
    # `company_url` is a page on simplify.jobs, not the company's site, so it is not kept.
    url = posting_url(row.get("url"))
    if not company or not title or url is None:
        return None
    return RawListing(
        source="simplify",
        company=company,
        title=title,
        url=url,
        locations=locations,
        posted_at=_from_unix(row.get("date_posted")),
    )


def _from_unix(value: object) -> datetime | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return datetime.fromtimestamp(value, UTC)
    except (OverflowError, OSError, ValueError):
        return None
