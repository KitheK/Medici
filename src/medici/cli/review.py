"""Join the stages that turn a posting into a review.

Each stage is a field of ``Stages`` with the signature agreed in ``docs/workstreams.md``, so a
finished stage is plugged in by passing it, not by editing the pipeline.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from http.client import HTTPException
from typing import Any

from medici.cli.card import CardPerson, Review
from medici.contacts import Contact, extract_contacts
from medici.fetch import Fetcher, NotAllowed, Page, Skipped
from medici.fetch.fetcher import ResponseTooLarge, TooManyRedirects
from medici.model import ModelClient, ModelError, TransportError
from medici.posting import Posting, parse_posting
from medici.store.identity import PersonKey

MAX_PEOPLE = 3
MAX_PER_LABEL = {"recruiter": 1, "team": 2}
OPTED_OUT_MASK = "[opted out]"
_ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")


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
    # medici.optout.service.is_person_suppressed on the user's database, key bound. Asked with
    # the name and the posting's company, and again with the guessed address.
    is_person_suppressed: Callable[[PersonKey], bool] | None = None
    # medici.email guess_email with mx_lookup already bound: (name, domain, pages)
    guess_email: Callable[[str, str, Sequence[Page]], Any] | None = None
    # writes the resume PDF and returns the path to show, or "not made (why)"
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


def _opt_out_check(posting: Posting, stages: Stages) -> Callable[[Contact], bool]:
    """By name and company, and by every address the page shows beside the person: someone may
    have opted out by email alone, and the page may publish that address without any guess."""
    company = posting.company or ""

    def is_suppressed(contact: Contact) -> bool:
        if stages.is_suppressed is not None and stages.is_suppressed(contact):
            return True
        check = stages.is_person_suppressed
        if check is None:
            return False
        if check(PersonKey(name=contact.name, company=company)):
            return True
        shown = set(_ADDRESS.findall(f"{contact.excerpt} {contact.role_text}"))
        return any(check(PersonKey(name=contact.name, company=company, email=a)) for a in shown)

    return is_suppressed


def _name_parts(contact: Contact) -> set[str]:
    return {part for part in re.findall(r"\w+", contact.name.casefold()) if len(part) >= 3}


def _masked(
    text: str, opted_out: Sequence[Contact], address_opted_out: Callable[[str], bool]
) -> str:
    """``text`` without the names of people who opted out, or any address that is theirs: one
    shown beside them, one whose local part carries their name, or one on the opt-out list."""
    parts = set().union(*(_name_parts(c) for c in opted_out)) if opted_out else set()
    theirs = {
        a.casefold() for c in opted_out for a in _ADDRESS.findall(f"{c.excerpt} {c.role_text}")
    }

    def address(match: re.Match[str]) -> str:
        found = match.group(0)
        local = set(re.findall(r"\w+", found.partition("@")[0].casefold()))
        if found.casefold() in theirs or local & parts or address_opted_out(found):
            return OPTED_OUT_MASK
        return found

    text = _ADDRESS.sub(address, text)
    for contact in opted_out:
        if contact.name.strip():
            pattern = rf"(?<!\w){re.escape(contact.name.strip())}(?!\w)"
            text = re.sub(pattern, OPTED_OUT_MASK, text, flags=re.IGNORECASE)
    return text


def _without_opted_out(
    people: list[CardPerson], opted_out: Sequence[Contact], posting: Posting, stages: Stages
) -> list[CardPerson]:
    """Nobody who opted out is named anywhere on the card, not even in another person's excerpt."""
    check = stages.is_person_suppressed
    company = posting.company or ""

    def address_opted_out(address: str) -> bool:
        return check is not None and check(PersonKey(company=company, email=address))

    return [
        replace(
            p,
            contact=replace(
                p.contact,
                excerpt=_masked(p.contact.excerpt, opted_out, address_opted_out),
                role_text=_masked(p.contact.role_text, opted_out, address_opted_out),
            ),
        )
        for p in people
    ]


def _choose(
    posting: Posting,
    contacts: list[Contact],
    stages: Stages,
    is_suppressed: Callable[[Contact], bool],
) -> list[CardPerson]:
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


def _address_opted_out(person: CardPerson, posting: Posting, stages: Stages) -> bool:
    """Checked again with the guessed address: someone may have opted out by email alone."""
    address = getattr(person.email, "address", None)
    if not address or stages.is_person_suppressed is None:
        return False
    who = PersonKey(name=person.contact.name, company=posting.company or "", email=address)
    return stages.is_person_suppressed(who)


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

    is_suppressed = _opt_out_check(posting, stages)
    people = _choose(posting, contacts, stages, is_suppressed)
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
        late = [p.contact for p in people if _address_opted_out(p, posting, stages)]
        people = [p for p in people if p.contact not in late]
    else:
        late = []
    opted_out = [c for c in contacts if is_suppressed(c)] + late
    people = _without_opted_out(people, opted_out, posting, stages)
    if not people:
        raise ReviewError("No contacts found that can be shown with a source.")
    return Review(
        posting=posting,
        people=tuple(people),
        ranked=stages.choose_people is not None,
        optouts_checked=stages.is_suppressed is not None or stages.is_person_suppressed is not None,
        resume_path=stages.make_resume(posting) if stages.make_resume is not None else None,
    )
