"""Who a person is, for opt-outs: one clean-up and one set of HMACs for everyone to share.

A person is name plus company, and also their email and profile URL when known. Lives in
``store`` so that saving and opting out use the same rules without an import cycle.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field

from medici.store.suppression import identifier_hmac

_EMAIL = re.compile(r"[^\s@/]+@[^\s@/]+")
_EMAIL_IN_TEXT = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_SCHEME = re.compile(r"https?://", re.IGNORECASE)
_BARE_URL = re.compile(r"[\w-]+(\.[\w-]+)+(:\d+)?/\S*")
_COMBINING_ACCENTS = re.compile("[\u0300-\u036f]")
_LEGAL_SUFFIXES = frozenset(
    {"co", "company", "corp", "corporation", "gmbh", "inc", "incorporated", "limited", "llc"}
    | {"llp", "ltd", "plc"}
)


@dataclass(frozen=True, slots=True)
class PersonKey:
    """Every identifier known for one person. The repr hides them, so logs cannot leak them."""

    name: str | None = field(default=None, repr=False)
    company: str | None = field(default=None, repr=False)
    email: str | None = field(default=None, repr=False)
    profile_url: str | None = field(default=None, repr=False)


def _canonical_email(raw: str) -> str:
    value = raw.strip().lower()
    if value.startswith("mailto:"):
        value = value[7:].split("?", 1)[0]
    return value.strip().rstrip("/")


def _canonical_url(raw: str) -> str:
    """Ignore scheme, ``www.``, case and trailing slashes; keep queries, which can name people."""
    value = _SCHEME.sub("", raw.strip(), count=1).lower().removeprefix("www.").rstrip("/")
    return f"https://{value}" if value else ""


def person_from_identifier(raw: str, *, company: str | None = None) -> PersonKey:
    """Read one free-form identifier as an email, a profile URL or, failing both, a name."""
    value = raw.strip()
    if _SCHEME.match(value) or _BARE_URL.fullmatch(value):
        return PersonKey(company=company, profile_url=_canonical_url(value))
    email = _canonical_email(value)
    if _EMAIL.fullmatch(email):
        return PersonKey(company=company, email=email)
    return PersonKey(name=value or None, company=company)


def canonicalize_identifier(raw: str) -> str:
    """Normalize one identifier so mixed-case, mailto and trailing-slash forms hash the same."""
    person = person_from_identifier(raw)
    return person.email or person.profile_url or (person.name or "").lower()


def _words(text: str | None) -> list[str]:
    """Case-, accent- and punctuation-insensitive words of a name or company."""
    folded = unicodedata.normalize("NFKD", text or "").casefold()
    folded = unicodedata.normalize("NFKC", _COMBINING_ACCENTS.sub("", folded))
    return "".join(
        " " if unicodedata.category(char)[0] in "PSZC" else char for char in folded
    ).split()


def has_words(text: str | None) -> bool:
    return bool(_words(text))


def _company_words(text: str | None) -> list[str]:
    words = _words(text)
    while len(words) > 1 and words[-1] in _LEGAL_SUFFIXES:
        words.pop()
    return words


def _tagged(tag: str, *parts: list[str]) -> str:
    """JSON, so a name cannot run into a company or be mistaken for an email."""
    return json.dumps([tag, *(" ".join(part) for part in parts)])


def contact_point_digests(person: PersonKey, key: bytes) -> set[str]:
    """HMACs of the email and profile URL only."""
    email = _canonical_email(person.email or "")
    url = _canonical_url(person.profile_url or "")
    return {identifier_hmac(value, key) for value in (email, url) if value}


def excerpt_email_digests(excerpt: str, key: bytes) -> set[str]:
    """HMACs of the whole email addresses that appear in page text."""
    return {identifier_hmac(email, key) for email in _EMAIL_IN_TEXT.findall(excerpt)}


def opt_out_digests(person: PersonKey, key: bytes) -> set[str]:
    """What to record when this person opts out. Empty when nothing singles them out."""
    digests = contact_point_digests(person, key)
    name, company = _words(person.name), _company_words(person.company)
    if name and company:
        digests.add(identifier_hmac(_tagged("person", name, company), key))
        # Compared only with records whose company is unknown: see lookup_digests.
        digests.add(identifier_hmac(_tagged("name", name), key))
    return digests


def lookup_digests(person: PersonKey, key: bytes) -> set[str]:
    """What to look for when asking whether this person opted out.

    Without a company, a namesake cannot be told apart from someone who opted out, so the name
    alone is compared and the person counts as opted out. With a company it never is.
    """
    digests = contact_point_digests(person, key)
    name, company = _words(person.name), _company_words(person.company)
    if name and company:
        digests.add(identifier_hmac(_tagged("person", name, company), key))
    elif name:
        digests.add(identifier_hmac(_tagged("name", name), key))
    return digests | _first_release_digests(person, key)


def _first_release_digests(person: PersonKey, key: bytes) -> set[str]:
    """Forms recorded before E3-5 (bare names, URLs as typed), so those opt-outs still count."""
    forms = [person.name] if has_words(person.name) else []
    url = _canonical_url(person.profile_url or "").removeprefix("https://")
    if url:
        forms += [f"{scheme}://{www}{url}" for scheme in ("http", "https") for www in ("", "www.")]
    return {identifier_hmac(form, key) for form in forms}
