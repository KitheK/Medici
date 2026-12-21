"""Recognise one person the way ``medici.store.identity`` does (E3-5).

That module is on an open branch, so its clean-up rules are repeated here. Once it merges, import
them from there and delete the copies.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Protocol

_SCHEME = re.compile(r"https?://", re.IGNORECASE)
_EMAIL_IN_TEXT = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_COMBINING_ACCENTS = re.compile("[\u0300-\u036f]")
_LEGAL_SUFFIXES = frozenset(
    {"co", "company", "corp", "corporation", "gmbh", "inc", "incorporated", "limited", "llc"}
    | {"llp", "ltd", "plc"}
)


class PersonLike(Protocol):
    """The shape of ``PersonKey``."""

    @property
    def name(self) -> str | None: ...
    @property
    def company(self) -> str | None: ...
    @property
    def email(self) -> str | None: ...
    @property
    def profile_url(self) -> str | None: ...


def name_words(text: str | None) -> str:
    """Case-, accent- and punctuation-insensitive words, separated by single spaces."""
    folded = unicodedata.normalize("NFKD", text or "").casefold()
    folded = unicodedata.normalize("NFKC", _COMBINING_ACCENTS.sub("", folded))
    spaced = "".join(" " if unicodedata.category(c)[0] in "PSZC" else c for c in folded)
    return " ".join(spaced.split())


def company_words(text: str | None) -> str:
    words = name_words(text).split()
    while len(words) > 1 and words[-1] in _LEGAL_SUFFIXES:
        words.pop()
    return " ".join(words)


def clean_email(raw: str | None) -> str:
    value = (raw or "").strip().lower()
    if value.startswith("mailto:"):
        value = value[7:].split("?", 1)[0]
    return value.strip().rstrip("/")


def clean_url(raw: str | None) -> str:
    return _SCHEME.sub("", (raw or "").strip(), count=1).lower().removeprefix("www.").rstrip("/")


def text_in(value: Any) -> str:
    """All the text inside a JSON value."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return "\n".join(text_in(item) for item in value)
    return value if isinstance(value, str) else ""


@dataclass(slots=True)
class Target:
    """What identifies the person being forgotten. Never shown in a repr."""

    people: set[tuple[str, str]] = field(default_factory=set, repr=False)  # (name, company)
    emails: set[str] = field(default_factory=set, repr=False)
    urls: set[str] = field(default_factory=set, repr=False)

    @classmethod
    def of(cls, person: PersonLike) -> Target:
        target = cls(
            emails={clean_email(person.email)} - {""}, urls={clean_url(person.profile_url)} - {""}
        )
        target.add_name(person.name, person.company)
        if not (target.people or target.emails or target.urls):
            raise ValueError("needs an email, a profile URL, or a name with a company")
        return target

    def add_name(self, name: str | None, company: str | None) -> None:
        pair = name_words(name), company_words(company)
        if all(pair):
            self.people.add(pair)

    def is_named(self, name: str, company: str) -> bool:
        return (name_words(name), company_words(company)) in self.people

    def has_email(self, *addresses: str | None) -> bool:
        return any(clean_email(address) in self.emails for address in addresses)

    def email_in(self, text: str) -> bool:
        return self.has_email(*_EMAIL_IN_TEXT.findall(text))

    def mentioned_in(self, text: str, company: str) -> bool:
        """True when the text holds their email, or names them and is about their company."""
        words = f" {name_words(text)} "
        about = company_words(company)
        named = any(about == known and f" {name} " in words for name, known in self.people)
        return named or self.email_in(text)
