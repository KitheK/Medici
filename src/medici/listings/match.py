"""Recognise one person the way the opt-out store does, with ``medici.store.identity``."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from medici.store import identity
from medici.store.identity import PersonKey

_EMAIL_IN_TEXT = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def name_words(text: str | None) -> str:
    """Case-, accent- and punctuation-insensitive words, separated by single spaces."""
    return " ".join(identity._words(text))


def company_words(text: str | None) -> str:
    return " ".join(identity._company_words(text))


def clean_email(raw: str | None) -> str:
    return identity._canonical_email(raw or "")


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

    @classmethod
    def of(cls, person: PersonKey) -> Target:
        """Raises ValueError when nothing singles the person out.

        A profile URL is accepted but matches nothing here: the store keeps only the page where a
        person was found, which may list colleagues too.
        """
        target = cls(emails={clean_email(person.email)} - {""})
        target.add_name(person.name, person.company)
        if not (target.people or target.emails or identity.has_words(person.profile_url)):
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
