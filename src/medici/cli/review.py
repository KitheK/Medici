"""Join the stages that turn a posting into a review.

Each stage is a field of ``Stages`` with the signature agreed in ``docs/workstreams.md``, so a
finished stage is plugged in by passing it, not by editing the pipeline.
"""

from __future__ import annotations

import re
import unicodedata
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
from medici.store.identity import PersonKey

MAX_PEOPLE = 3
MAX_PER_LABEL = {"recruiter": 1, "team": 2}
# Unicode-aware, like the store's own pattern: "josé@…" is an address too.
_ADDRESS = re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)+")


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
    # A fetcher allowed to read the posting's own domain, once it is known (as in
    # ``medici.research.run``). None: use ``fetcher`` as given.
    fetcher_for: Callable[[str], Fetcher] | None = None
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
    base = stages.fetcher_for(domain) if stages.fetcher_for is not None else stages.fetcher
    fetcher = _SkipRecorder(base)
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
        # The addresses printed beside them, checked as theirs: an opt-out by email alone.
        shown = set(_ADDRESS.findall(f"{contact.excerpt} {contact.role_text}"))
        return any(check(PersonKey(name=contact.name, company=company, email=a)) for a in shown)

    return is_suppressed


def _fold(text: str) -> str:
    """For matching names: no case, no accents, no invisible characters such as soft hyphens."""
    decomposed = unicodedata.normalize("NFKD", text)
    kept = "".join(
        ch
        for ch in decomposed
        if not unicodedata.combining(ch) and not unicodedata.category(ch).startswith("C")
    )
    return kept.casefold()


def _names_someone_opted_out(
    person: CardPerson, opted_out: Sequence[Contact], posting: Posting, stages: Stages
) -> bool:
    """True when this person's excerpt or role text names someone who opted out: by full name,
    by surname, or by an address that is theirs or is on the opt-out list. Excerpts stay exact,
    so such a person is dropped rather than shown with words cut out."""
    text = f"{person.contact.excerpt} {person.contact.role_text}"
    folded = _fold(text)
    for contact in opted_out:
        words = re.findall(r"\w+", _fold(contact.name))
        for needle in {_fold(contact.name).strip(), *(words[-1:] if len(words) > 1 else [])}:
            if len(needle) >= 3 and re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", folded):
                return True
    theirs = {
        a.casefold() for c in opted_out for a in _ADDRESS.findall(f"{c.excerpt} {c.role_text}")
    }
    check, company = stages.is_person_suppressed, posting.company or ""
    for address in _ADDRESS.findall(text):
        if address.casefold() in theirs:
            return True
        if check is not None and check(PersonKey(company=company, email=address)):
            return True
    if check is None:
        return False
    # Someone the model did not list may still be named here: ask about every run of two or
    # three capitalised words, as a name would be written.
    own = _fold(person.contact.name)
    shown = unicodedata.normalize("NFC", text.replace("\u00ad", ""))
    for sentence in re.split(r"[^\w\s'-]+", shown):
        words = sentence.split()
        for start in range(len(words)):
            for size in (2, 3):
                run = words[start : start + size]
                if len(run) < size or not all(w[:1].isupper() for w in run):
                    continue
                name = " ".join(run)
                if _fold(name) != own and check(PersonKey(name=name, company=company)):
                    return True
    return False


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
    opted_out = [c for c in contacts if is_suppressed(c)]

    def hidden(contact: Contact) -> bool:
        # Checked before the cap, so the next candidate takes the place of anyone hidden.
        return is_suppressed(contact) or _names_someone_opted_out(
            CardPerson(contact), opted_out, posting, stages
        )

    people = _choose(posting, contacts, stages, hidden)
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
    opted_out += late
    people = [p for p in people if not _names_someone_opted_out(p, opted_out, posting, stages)]
    if not people:
        raise ReviewError("No contacts found that can be shown with a source.")
    return Review(
        posting=posting,
        people=tuple(people),
        ranked=stages.choose_people is not None,
        optouts_checked=stages.is_suppressed is not None or stages.is_person_suppressed is not None,
        resume_path=stages.make_resume(posting) if stages.make_resume is not None else None,
    )
