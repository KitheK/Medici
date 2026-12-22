"""One adapter per board: where its public feed is, and how to read one job from it.

Documentation, read 2026-12-21:
  Greenhouse  https://docs.greenhouse.io/job-board.html
  Lever       https://github.com/lever/postings-api
  Ashby       https://developers.ashbyhq.com/docs/public-job-posting-api

Two date fields are in the feeds but not in the documentation of the list endpoint: Greenhouse's
`first_published` (documented for a single job only) and Lever's `createdAt`. A job without its
date keeps no date. Greenhouse's `updated_at` is never used instead: any edit would make an old role
look new.
"""

from __future__ import annotations

import html
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

from medici.sources.boards.companies import Board
from medici.sources.boards.text import bounded, html_to_text
from medici.sources.lists.canada import is_canadian
from medici.sources.lists.common import clean_text, posting_url


@dataclass(frozen=True, slots=True)
class BoardJob:
    title: str
    url: str
    locations: tuple[str, ...]
    in_canada: bool
    posted_at: datetime | None
    description: str | None
    team: str = ""
    job_type: str = ""
    company: str | None = None  # only Greenhouse says


@dataclass(frozen=True, slots=True)
class Feed:
    url: str  # with a place for the company's slug
    jobs: Callable[[Any], Any]
    read: Callable[[Mapping[str, Any]], BoardJob | None]

    def url_for(self, slug: str) -> str:
        return self.url.format(quote(slug, safe=""))


def _greenhouse(job: Mapping[str, Any]) -> BoardJob | None:
    place = clean_text(_map(job.get("location")).get("name"))
    content = job.get("content")
    return _job(
        title=job.get("title"),
        url=job.get("absolute_url"),
        locations=[place],
        in_canada=is_canadian(place),
        posted_at=_iso(job.get("first_published")),
        # The feed sends its HTML with the tags themselves escaped.
        description=html_to_text(html.unescape(content)) if isinstance(content, str) else "",
        team=_join(_map(d).get("name") for d in _list(job.get("departments"))),
        company=clean_text(job.get("company_name")) or None,
    )


def _lever(job: Mapping[str, Any]) -> BoardJob | None:
    categories = _map(job.get("categories"))
    first = clean_text(categories.get("location"))
    others = [clean_text(p) for p in _list(categories.get("allLocations"))]
    others = [p for p in others if p != first]
    sections = [_text(job.get("descriptionPlain"))]
    for part in map(_map, _list(job.get("lists"))):
        items = html_to_text(_text(part.get("content")))
        sections.append(f"{clean_text(part.get('text'))}\n{items}".strip())
    sections.append(_text(job.get("additionalPlain")))
    return _job(
        title=job.get("text"),
        url=job.get("hostedUrl"),
        locations=[first, *others],
        in_canada=_in_canada(first, job.get("country")) or any(map(is_canadian, others)),
        posted_at=_unix_ms(job.get("createdAt")),
        description="\n\n".join(s for s in sections if s.strip()),
        team=_join([categories.get("team"), categories.get("department")]),
        job_type=clean_text(categories.get("commitment")),
    )


def _ashby(job: Mapping[str, Any]) -> BoardJob | None:
    if job.get("isListed") is False:
        return None
    # The documentation's table and the feed nest the address differently; both are read.
    places = [(clean_text(job.get("location")), _country(job.get("address")))]
    for second in map(_map, _list(job.get("secondaryLocations"))):
        places.append((clean_text(second.get("location")), _country(second.get("address"))))
    return _job(
        title=job.get("title"),
        url=job.get("jobUrl"),
        locations=[place for place, _ in places],
        in_canada=any(_in_canada(place, country) for place, country in places),
        posted_at=_iso(job.get("publishedAt")),
        description=_text(job.get("descriptionPlain")),
        team=_join([job.get("team"), job.get("department")]),
        job_type=clean_text(job.get("employmentType")),
    )


FEEDS: dict[Board, Feed] = {
    "greenhouse": Feed(
        "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
        lambda data: data["jobs"],
        _greenhouse,
    ),
    "lever": Feed("https://api.lever.co/v0/postings/{}?mode=json", lambda data: data, _lever),
    "lever-eu": Feed("https://api.eu.lever.co/v0/postings/{}?mode=json", lambda d: d, _lever),
    "ashby": Feed(
        "https://api.ashbyhq.com/posting-api/job-board/{}", lambda data: data["jobs"], _ashby
    ),
}


def _job(*, title, url, locations, posted_at, description, **rest) -> BoardJob | None:
    title, link = clean_text(title), posting_url(url)
    if not title or link is None:
        return None
    return BoardJob(
        title=title,
        url=link,
        locations=tuple(dict.fromkeys(place for place in locations if place)),
        posted_at=posted_at,
        description=bounded(description),
        **rest,
    )


def _in_canada(place: str, country: object) -> bool:
    """Trust the board's country field; fall back to the text when it is missing."""
    code = clean_text(country).lower()
    if not code:
        return is_canadian(place)
    return code in ("ca", "can", "canada") or "canada" in place.lower()


def _country(address: object) -> object:
    address = _map(address)
    return _map(address.get("postalAddress", address)).get("addressCountry")


def _iso(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value)
        return (moment if moment.tzinfo else moment.replace(tzinfo=UTC)).astimezone(UTC)
    except (ValueError, OverflowError):
        return None


def _unix_ms(value: object) -> datetime | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return datetime.fromtimestamp(value / 1000, UTC)
    except (ValueError, OverflowError, OSError):
        return None


def _map(value: object) -> Mapping[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: object) -> list[Any]:
    return value if isinstance(value, list) else []


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _join(values: Iterable[object]) -> str:
    return " ".join(text for value in values if (text := clean_text(value)))
