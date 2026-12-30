"""Read every company's feed and keep the newest Canadian tech internships and co-ops."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from queue import SimpleQueue
from threading import Event
from urllib.error import HTTPError
from urllib.parse import urlsplit

from medici.fetch.ratelimit import RateLimiter
from medici.listings.models import RawListing, listing_key
from medici.sources.boards import settings
from medici.sources.boards.companies import BoardCompany
from medici.sources.boards.feeds import FEEDS
from medici.sources.boards.schedule import BoardSchedule
from medici.sources.lists.common import is_recent

log = logging.getLogger(__name__)
_CLOSED = frozenset({404, 410})


class BoardsUnavailable(RuntimeError):
    """No company's feed could be read, so an empty answer would be misleading."""


def fetch_boards(
    get_text: Callable[[str], str],
    companies: Iterable[BoardCompany],
    *,
    now: datetime,
    limit: int = settings.MAX_ROLES,
    limiter: RateLimiter | None = None,
    schedule: BoardSchedule | None = None,
    batch: int = settings.BATCH,
    on_progress: Callable[[int, int], None] | None = None,
) -> list[RawListing]:
    """At most `limit` roles (never more than 200) that pass `settings`, newest first, undated last.

    Waits so each feed host gets at most one request a second. A company that fails is logged and
    skipped. With a `schedule`, only the `batch` companies that have waited longest are read, and
    they count as read once the run finishes. `on_progress` gets (done, total) after each company.
    `get_text` must stop an oversized download; a feed over `MAX_FEED_CHARS` that gets through is
    not parsed.
    """
    limiter = limiter or RateLimiter()
    companies = list(companies)
    if schedule is not None:
        companies = schedule.next_batch(companies, batch)

    def read(company: BoardCompany) -> list[RawListing]:
        url = FEEDS[company.board].url_for(company.slug)
        limiter.wait(urlsplit(url).netloc)
        return _roles(get_text(url), company, now)

    found: list[RawListing] = []
    failed = closed = 0
    for done, (company, answer) in enumerate(_read_all(companies, read), start=1):
        if isinstance(answer, HTTPError) and answer.code in _CLOSED:
            closed += 1
        elif isinstance(answer, Exception):
            failed += 1
            log.info("skipped %s board %s: %s", company.board, company.slug, type(answer).__name__)
        elif isinstance(answer, BaseException):
            raise answer  # the user stopped the run
        else:
            found.extend(answer)
        if on_progress is not None:
            on_progress(done, len(companies))
    if companies and failed + closed == len(companies):
        raise BoardsUnavailable(f"none of {len(companies)} job boards could be read")
    if closed:
        log.info("%d of %d job boards have closed", closed, len(companies))
    if failed:
        log.warning("%d of %d job boards could not be read", failed, len(companies))
    if schedule is not None:
        schedule.mark_read(companies, now)
    found.sort(key=lambda role: (role.posted_at is not None, role.posted_at or now), reverse=True)
    return _unique(found)[: max(0, min(limit, settings.MAX_ROLES))]


def _read_all(
    companies: list[BoardCompany], read: Callable[[BoardCompany], list[RawListing]]
) -> Iterator[tuple[BoardCompany, list[RawListing] | BaseException]]:
    """Each company with its roles, or what went wrong. Every board's host has its own thread."""
    queues: dict[str, list[BoardCompany]] = {}
    for company in companies:
        queues.setdefault(company.board, []).append(company)
    answers: SimpleQueue[tuple[BoardCompany, list[RawListing] | BaseException]] = SimpleQueue()
    stop = Event()

    def read_host(own: list[BoardCompany]) -> None:
        for company in own:
            if stop.is_set():
                return
            try:
                answers.put((company, read(company)))
            except Exception as error:  # noqa: BLE001 - one bad company must not stop the others
                answers.put((company, error))
            except BaseException as error:  # noqa: BLE001 - raised again by the caller
                stop.set()
                answers.put((company, error))

    with ThreadPoolExecutor(max(1, len(queues))) as pool:
        try:
            for own in queues.values():
                pool.submit(read_host, own)
            for _ in companies:
                yield answers.get()
        finally:
            stop.set()


def _roles(text: str, company: BoardCompany, now: datetime) -> list[RawListing]:
    if len(text) > settings.MAX_FEED_CHARS:
        raise ValueError("feed is too large")
    feed = FEEDS[company.board]
    jobs = feed.jobs(json.loads(text))
    if not isinstance(jobs, list):
        raise ValueError("feed has no list of jobs")
    return [role for job in jobs if (role := _role(job, company, now)) is not None]


def _role(raw: object, company: BoardCompany, now: datetime) -> RawListing | None:
    job = FEEDS[company.board].read(raw) if isinstance(raw, dict) else None
    if job is None or not job.in_canada:
        return None
    if not _young_enough(job.posted_at, now):
        return None
    if not settings.ROLE_FILTER(job.title, team=job.team, job_type=job.job_type):
        return None
    return RawListing(
        source="boards",
        company=company.name or job.company or _name_from_slug(company.slug),
        title=job.title,
        url=job.url,
        locations=job.locations,
        posted_at=job.posted_at,
        description=job.description,
    )


def _young_enough(posted_at: datetime | None, now: datetime) -> bool:
    age = settings.MAX_POSTING_AGE
    if age is None:
        return True
    return posted_at is not None and is_recent(posted_at, now, max_age=age)


def _name_from_slug(slug: str) -> str:
    words = slug.replace("-", " ").replace("_", " ").split()
    return " ".join(word if word != word.lower() else word.capitalize() for word in words)


def _unique(roles: list[RawListing]) -> list[RawListing]:
    """Drop the same link twice, and the same job posted twice for the same places."""
    kept: list[RawListing] = []
    seen: set[object] = set()
    for role in roles:
        same_link = listing_key(role.url)
        same_job = (role.company.lower(), role.title.lower(), frozenset(role.locations))
        if same_link not in seen and same_job not in seen:
            kept.append(role)
        seen |= {same_link, same_job}
    return kept
