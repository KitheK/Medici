"""Whether a text names someone who opted out. Only keyed hashes of them are kept.

So the text is asked, word by word: each run of a few words is hashed as a name at the listing's
company, the way the opt-out was, and looked up. The rule is that of ``match.Target``, which clears
what is already here when someone opts out.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import sqlite3
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field

from medici.store import identity
from medici.store.identity import PersonKey
from medici.store.suppression import suppression_key_from_env

_MOST_WORDS = 12  # in a name, where each part of a hyphenated one counts
_MOST_WORDS_AT_FIRST = 4
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_ADDRESS = re.compile(r"(?<![\w.-])(?:[\w-]+\.)+[\w-]+(?::\d+)?(?:/[^\s<>\"']*)?")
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
        for address in set(_ADDRESS.findall(text)):
            whole = address.rstrip(_AFTER)
            # A posting may add what follows the page; an address may also need it to name someone.
            for form in {whole, re.split(r"[?#]", whole)[0]}:
                points.append(PersonKey(profile_url=form))
        if any(self.digests & identity.lookup_digests(point, self.key) for point in points):
            return True
        return any(digest in self.digests for digest in _digests(text, company, self.key))


def _digests(text: str, company: str, key: bytes) -> Iterator[str]:
    """What an opt-out by name would have been recorded as, for each run of words.

    The same as ``identity.lookup_digests`` for each run, but each is hashed on from the one before:
    a description has thousands.
    """
    about = json.dumps(" ".join(identity._company_words(company)))
    # Without a company, a namesake cannot be told apart, so the name alone is compared.
    tag, end = ("person", f'", {about}]') if about != '""' else ("name", '"]')
    start = hmac.new(key, f'["{tag}", "'.encode(), hashlib.sha256)
    words = [(json.dumps(" ".join(word))[1:-1], at, to) for word, at, to in _words(text)]
    seen: set[str] = set()
    for first, (_word, at, _to) in enumerate(words):
        mac, run = start.copy(), ""
        for number, (word, _at, to) in enumerate(words[first : first + _MOST_WORDS]):
            more = f" {word}" if run else word
            mac.update(more.encode())
            run += more
            if run not in seen:
                seen.add(run)
                whole = mac.copy()
                whole.update(end.encode())
                yield whole.hexdigest()
            if number < _MOST_WORDS_AT_FIRST:  # the first release recorded a name as it was typed
                yield hmac.new(key, text[at:to].lower().encode(), hashlib.sha256).hexdigest()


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
