"""Join the stages that turn a posting into a review.

Each stage is a field of ``Stages`` with the signature agreed in ``docs/workstreams.md``, so a
finished stage is plugged in by passing it, not by editing the pipeline.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from http.client import HTTPException
from typing import Any

from medici.cli.card import CardPerson, Review
from medici.contacts import Contact, extract_contacts
from medici.fetch import Fetcher, NotAllowed, Page, Skipped
from medici.fetch.fetcher import ResponseTooLarge, TooManyRedirects
from medici.model import ModelClient, ModelError, TransportError
from medici.posting import Posting, parse_posting

MAX_PEOPLE = 3
MAX_PER_LABEL = {"recruiter": 1, "team": 2}


class ReviewError(Exception):
    """A message that is safe to show: it never includes page, posting or model text."""


def team_page_url(domain: str) -> str:
    return f"https://{domain}/team/"


def read_one_page(start_url: str, fetcher: Fetcher) -> list[Page]:
    """Read only the start page. ``medici.crawl.crawler.crawl`` has the same shape."""
    result = fetcher.get(start_url)
    return [result] if isinstance(result, Page) else []


@dataclass(frozen=True, slots=True)
class Stages:
    client: ModelClient
    fetcher: Fetcher
    start_url_for: Callable[[str], str] = team_page_url
    crawl: Callable[[str, Fetcher], Sequence[Page]] = read_one_page
    # medici.scoring.score.choose_people; items have .contact, .label and .confidence
    choose_people: Callable[..., Sequence[Any]] | None = None
    is_suppressed: Callable[[Contact], bool] | None = None
    # medici.email guess_email with mx_lookup already bound: (name, domain, pages)
    guess_email: Callable[[str, str, Sequence[Page]], Any] | None = None
    # writes the resume PDF and returns the path to show
    make_resume: Callable[[Posting], str] | None = None


class _SkipRecorder:
    """Wraps the fetcher so a robots.txt block can be reported whichever crawler runs."""

    def __init__(self, fetcher: Fetcher) -> None:
        self._fetcher = fetcher
        self.blocked = False

    def get(self, url: str) -> Page | Skipped:
        result = self._fetcher.get(url)
        self.blocked = self.blocked or isinstance(result, Skipped)
        return result


def _read_pages(domain: str, stages: Stages) -> Sequence[Page]:
    fetcher = _SkipRecorder(stages.fetcher)
    try:
        pages = stages.crawl(stages.start_url_for(domain), fetcher)
    except NotAllowed:
        raise ReviewError(
            "The company site is not on the allowlist, so it was not fetched."
        ) from None
    except (OSError, HTTPException, ResponseTooLarge, TooManyRedirects) as err:
        code = getattr(err, "code", None)
        detail = f" (HTTP {code})" if isinstance(code, int) else ""
        raise ReviewError(f"The company page could not be read{detail}.") from None
    if pages:
        return pages
    if fetcher.blocked:
        raise ReviewError("The company's robots.txt does not allow this page, so it was not read.")
    raise ReviewError("No company page could be read.")


def _choose(posting: Posting, contacts: list[Contact], stages: Stages) -> list[CardPerson]:
    is_suppressed = stages.is_suppressed or (lambda contact: False)
    if stages.choose_people is None:
        people = [CardPerson(c) for c in contacts]
    else:
        people = [
            CardPerson(s.contact, label=s.label, confidence=s.confidence)
            for s in stages.choose_people(posting, contacts, is_suppressed=is_suppressed)
        ]
    # Opt-outs and the cap are safety rules, so they hold here whatever the scoring stage returns.
    kept: list[CardPerson] = []
    used: dict[str | None, int] = {}
    for person in people:
        if len(kept) == MAX_PEOPLE:
            break
        count = used.get(person.label, 0)
        if count >= MAX_PER_LABEL.get(person.label, MAX_PEOPLE) or is_suppressed(person.contact):
            continue
        used[person.label] = count + 1
        kept.append(person)
    return kept


def run_review(text: str, stages: Stages) -> Review:
    """Run every stage, or raise ``ReviewError`` with a message for the user."""
    try:
        posting = parse_posting(text, stages.client)
        if posting.domain is None:
            raise ReviewError(
                "This posting gives no company web domain, so there is no site to read. "
                "Medici never guesses one."
            )
        pages = _read_pages(posting.domain, stages)
        contacts = [c for page in pages for c in extract_contacts(page, stages.client)]
    except TransportError:
        raise ReviewError("The model could not be reached. Try again later.") from None
    except ModelError:
        raise ReviewError("The model did not return a usable answer. Try again.") from None

    people = _choose(posting, contacts, stages)
    if not people:
        raise ReviewError("No contacts found that can be shown with a source.")
    if stages.guess_email is not None:
        people = [
            CardPerson(
                p.contact,
                p.label,
                p.confidence,
                stages.guess_email(p.contact.name, posting.domain, pages),
            )
            for p in people
        ]
    return Review(
        posting=posting,
        people=tuple(people),
        ranked=stages.choose_people is not None,
        optouts_checked=stages.is_suppressed is not None,
        resume_path=stages.make_resume(posting) if stages.make_resume is not None else None,
    )
