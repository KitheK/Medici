"""Keep the user's own name, email, phone and links out of everything the tools return.

Their city stays where it is already public, in a posting or in the words about a person (owner,
2026-12-26, E18-3). It goes from what is written from their own facts.

The matching is that of ``medici.profile.resume_text``, which takes the same details out of a
pasted resume. Three kinds of text need three measures:

- ``public``: a posting. The full name goes, not each part of it: "May" is a month there.
- ``mine``: an email the user is to send. Each part of the name and the city go too.
- ``resume``: the user's own facts. Every address, number and link goes, whoever's it is.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from itertools import permutations
from typing import Any
from urllib.parse import unquote

from medici.profile import resume_text as plain
from medici.profile.resume_text import MARK, CannotClean, clean
from medici.resume.schema.facts import ContactFact, UserFacts

_INVISIBLE = r"[\s\u00ad\u200b-\u200f\u2060\ufeff]*"
# What could close, or open, the block a caller puts untrusted text in.
_MARKER = re.compile(rf"[<\uff1c\ufe64](?={_INVISIBLE}(?:/|\||\uff0f|untrusted))", re.IGNORECASE)
_GAP = r"[\W_]{1,3}"
# For ``clean``, which needs a name to look for, when the user has not saved one.
_NO_NAME = "qzxjqzxj"


def harmless(text: str) -> str:
    """``text`` with nothing in it that closes a block of data. Other text is left exactly as is."""
    return _MARKER.sub("\u2039", text)


class Own:
    """What identifies the user, as patterns. Has no repr of its own, so none can show them."""

    def __init__(self, facts: UserFacts | None) -> None:
        self._contact = (facts and facts.contact) or ContactFact(name="")
        links = [*self._contact.links]
        links += [project.link for project in (facts.projects if facts else ()) if project.link]
        self._details = list(_details(self._contact, links))
        self._name = _full_name(self._contact.name)
        self._city = _city(self._contact.city)

    def identifies(self, text: str) -> bool:
        """Whether this holds the user's full name, email, phone or a link."""
        text = plain._plain(text)
        return self._identity(text) != text

    def sweep(self, value: Any) -> Any:
        """A result with every text that identifies the user cleaned. Any other is unchanged."""
        if isinstance(value, dict):
            return {key: self.sweep(item) for key, item in value.items()}
        if isinstance(value, list | tuple):
            return [self.sweep(item) for item in value]
        if isinstance(value, str) and self.identifies(value):
            return self._identity(plain._plain(value))
        return value

    def url(self, address: str | None) -> str | None:
        """The address, or None when it is one of the user's own or holds a detail of theirs."""
        if address is None or self.identifies(address) or self.identifies(unquote(address)):
            return None
        return address

    def public(self, text: str) -> str:
        return harmless(self._identity(plain._plain(text)))

    def mine(self, text: str) -> str:
        text = self.public(text)
        if plain.is_name(self._contact.name):
            text = plain._without(text, plain._name_pattern([self._contact.name]))
        return plain._without(text, self._city) if self._city else text

    def resume(self, text: str) -> str:
        names = [self._contact.name] if plain.is_name(self._contact.name) else [_NO_NAME]
        try:
            return self.mine(clean(text, names, self._contact))
        except CannotClean:
            return MARK

    def _identity(self, text: str) -> str:
        for pattern in self._details:
            text = pattern.sub(MARK, text)
        return plain._without(text, self._name) if self._name else text


def _details(contact: ContactFact, links: list[str]) -> Iterator[re.Pattern[str]]:
    if contact.email:
        yield re.compile(rf"(?<![\w.+-]){re.escape(contact.email)}(?![\w-])", re.IGNORECASE)
    for link in sorted(links, key=len, reverse=True):
        bare = re.sub(r"^[a-z][a-z0-9+.-]*://(?:www\.)?", "", link, flags=re.IGNORECASE)
        yield re.compile(
            rf"(?<!\w)(?:https?://)?(?:www\.)?{re.escape(bare.rstrip('/'))}(?![\w-])"
            r"(?:[/?#][^\s|<>\"]*)?",
            re.IGNORECASE,
        )
    digits = re.sub(r"\D", "", contact.phone or "")[-10:]
    if len(digits) > 5:
        yield re.compile(r"(?<!\d)(?:\+?\d{1,3}\D{0,3})?" + r"\D{0,3}".join(digits) + r"(?!\d)")


def _full_name(name: str) -> re.Pattern[str] | None:
    """Two or more parts of the name together, in any order, or run together as in a username."""
    parts = plain._parts(name)
    words = list(dict.fromkeys(part for part in parts if len(part) > 1))
    if not words:
        return None
    if len(words) == 1:
        return re.compile(plain._word(words[0]))
    part = f"(?:{'|'.join(map(plain._word, sorted(words, key=len, reverse=True)))})"
    initial = rf"{plain._START}{plain._LETTER}{plain._END}"
    first, last = words[0], words[-1]
    joined = [a + b for a, b in permutations(words, 2)] + ["".join(parts), first[0] + last]
    choices = [
        rf"{part}(?:{_GAP}(?:{part}|{initial})){{0,3}}{_GAP}{part}",
        rf"{plain._START}{re.escape(first[0])}[ ._-]{{1,2}}{plain._word(last)}",
        *map(plain._word, sorted(set(joined), key=len, reverse=True)),
    ]
    return re.compile("|".join(choices))


def _city(city: str | None) -> re.Pattern[str] | None:
    """ "Halifax, NS" may be written "Halifax" alone."""
    places = {place.strip() for place in (city or "", (city or "").split(",")[0])}
    found = [r"[\s_+-]+".join(map(re.escape, plain._folded(place)[0].split())) for place in places]
    choices = "|".join(sorted(filter(None, found), key=len, reverse=True))
    return re.compile(rf"{plain._START}(?:{choices}){plain._END}") if choices else None
