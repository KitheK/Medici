"""Whether a text names someone who opted out. Only keyed hashes of them are kept.

So the text is asked, word by word: each run of a few words is hashed as a name at the listing's
company, the way the opt-out was, and looked up. The rule is that of ``match.Target``, which clears
what is already here when someone opts out.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import sqlite3
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field

from medici.store import identity
from medici.store.identity import PersonKey
from medici.store.suppression import suppression_key_from_env

_MOST_WORDS = 6  # in a name
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_ADDRESS = re.compile(r"(?<![\w.-])(?:[\w-]+\.)+[\w-]+(?::\d+)?/[^\s<>\"']+")
_AFTER = ".,;:!?)]}\u2019\u201d"  # what a sentence puts behind an address


@dataclass(frozen=True, slots=True)
class OptOuts:
    digests: frozenset[str] = field(repr=False)
    key: bytes | None = field(repr=False)

    @classmethod
    def load(cls, conn: sqlite3.Connection) -> OptOuts:
        table = "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'suppressions'"
        if conn.execute(table).fetchone() is None:  # a database with listings only
            return cls(frozenset(), None)
        rows = conn.execute("SELECT identifier_hmac FROM suppressions")
        digests = frozenset(row[0] for row in rows)
        try:
            return cls(digests, suppression_key_from_env() if digests else None)
        except RuntimeError:
            return cls(digests, None)

    @property
    def can_tell(self) -> bool:
        """False when people opted out, but the key that recognises them is missing."""
        return not self.digests or self.key is not None

    def named_in(self, text: str, company: str) -> bool:
        """Whether the text names someone who opted out at this company, or holds their email or
        profile address."""
        if not self.digests or self.key is None:
            return False
        points = [PersonKey(email=email) for email in set(_EMAIL.findall(text))]
        points += [
            PersonKey(profile_url=address.rstrip(_AFTER)) for address in set(_ADDRESS.findall(text))
        ]
        if any(self.digests & identity.lookup_digests(point, self.key) for point in points):
            return True
        started = hmac.new(self.key, digestmod=hashlib.sha256)
        for form in set(_forms(text, company)):
            mac = started.copy()
            mac.update(form.encode("utf-8"))
            if mac.hexdigest() in self.digests:
                return True
        return False


def _forms(text: str, company: str) -> Iterator[str]:
    """What an opt-out by name would have been recorded as, for each run of words."""
    about = identity._company_words(company)
    words = list(_words(text))
    for first in range(len(words)):
        name: list[str] = []
        for word, _start, end in words[first : first + _MOST_WORDS]:
            name += word
            if about:
                yield identity._tagged("person", name, about).lower()
            else:  # as in lookup_digests: a namesake cannot be told apart
                yield identity._tagged("name", name).lower()
            yield text[words[first][1] : end].lower()  # as the first release recorded a name


def _words(text: str) -> Iterator[tuple[list[str], int, int]]:
    """Each word as ``identity`` compares it, and where it stands."""
    start = None
    for at, char in enumerate(text + " "):
        if unicodedata.category(char)[0] in "PSZC":
            if start is not None:
                word = identity._words(text[start:at])
                if word:
                    yield word, start, at
            start = None
        elif start is None:
            start = at
