"""Format a review as plain text. Pure: no fetching, no model, no files."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Any

from medici.contacts import Contact
from medici.posting import Posting

MAX_FIELD_CHARS = 200
MAX_EXCERPT_CHARS = 300
_LABELS = {"recruiter": "suspected recruiter", "team": "suspected team member"}


@dataclass(frozen=True, slots=True)
class CardPerson:
    contact: Contact
    label: str | None = None  # "recruiter", "team", or None when nobody has ranked them
    confidence: str | None = None
    email: Any = None  # EmailGuess, NoGuess, or None when the email stage did not run


@dataclass(frozen=True, slots=True)
class Review:
    posting: Posting
    people: tuple[CardPerson, ...]
    ranked: bool = False
    optouts_checked: bool = False
    resume_path: str | None = None


def _clean(text: str, limit: int = MAX_FIELD_CHARS) -> str:
    """Flatten untrusted text to one line, without control or direction-changing characters."""
    flat = " ".join(text.split())
    safe = "".join(ch for ch in flat if not unicodedata.category(ch).startswith("C"))
    return safe if len(safe) <= limit else safe[:limit].rstrip() + "..."


def _email_lines(email: Any) -> list[str]:
    address = getattr(email, "address", None)
    if not address:
        return [f"Email: no guess ({_clean(email.reason)})"]
    lines = [f"Email: {_clean(address)} (unverified guess)"]
    sources = [_clean(url, len(url)) for url in getattr(email, "evidence_urls", ()) or ()]
    if sources:
        lines.append(f"Address format from: {', '.join(sources)}")
    return lines


def _person_lines(number: int, person: CardPerson) -> list[str]:
    label = _LABELS.get(person.label or "", "suspected contact")
    if person.confidence:
        label += f", {person.confidence} confidence"
    contact = person.contact
    lines = [f"{number}. {_clean(contact.name)} ({label})"]
    if role := _clean(contact.role_text):
        lines.append(f"   Role on the page: {role}")
    # A shortened link would not open, so the source is never cut.
    lines.append(f"   Source: {_clean(contact.source_url, len(contact.source_url))}")
    lines.append(f'   Excerpt: "{_clean(contact.excerpt, MAX_EXCERPT_CHARS)}"')
    if person.email is not None:
        lines += [f"   {line}" for line in _email_lines(person.email)]
    return lines


def format_card(review: Review) -> str:
    posting = review.posting
    title = _clean(posting.title or "Untitled role")
    company = _clean(posting.company or posting.domain or "unknown company")
    lines = ["Review card", f"Posting: {title} at {company}", ""]
    for number, person in enumerate(review.people, start=1):
        lines += [*_person_lines(number, person), ""]
    if review.resume_path:
        lines += [f"Resume: {review.resume_path}", ""]
    if not review.ranked:
        lines.append("Note: people are in page order, not ranked against the posting.")
    if not review.optouts_checked:
        lines.append("Note: the opt-out list was not checked.")
    lines.append("Open each source and check it yourself before you contact anyone.")
    return "\n".join(lines)
