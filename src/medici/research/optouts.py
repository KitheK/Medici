"""The one rule for whether a person who was found opted out, for research, the agent and the shared
tools."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable

from medici.contacts import Contact
from medici.email.evidence import normalise_domain
from medici.email.public_format import REPORTED_FORMATS
from medici.logging.safe import EMAIL
from medici.posting import Posting
from medici.store.identity import PersonKey

# Letters that are not a plain letter plus an accent, and the longer way some are written.
_PLAIN = str.maketrans({"ø": "o", "ß": "ss", "æ": "ae", "œ": "oe", "ł": "l", "đ": "d"})
_WRITTEN_OUT = _PLAIN | str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "å": "aa", "ø": "oe"})


def _spellings(name: str) -> set[tuple[str, str]]:
    """The first and last names an address could be built from, in plain letters: "Jörg" as jorg
    and joerg, "de Souza" as souza and desouza, hyphens kept and dropped."""
    found = set()
    for table in (_PLAIN, _WRITTEN_OUT):
        text = unicodedata.normalize("NFC", name).lower().translate(table)
        letters = re.sub(r"[^a-z\s-]", "", unicodedata.normalize("NFKD", text))
        words = [word for part in letters.split() if (word := part.strip("-"))]
        if len(words) < 2:
            continue
        for last in (words[-1], "".join(words[1:])):
            found.add((words[0], last))
            found.add((words[0].replace("-", ""), last.replace("-", "")))
    return found


def _likely_addresses(name: str, domain: str | None) -> set[str]:
    """Every address the formats Medici knows would give this name. Only for opt-out checks:
    these are never shown or stored."""
    host = normalise_domain(domain or "")
    if host is None:
        return set()
    return {
        f"{form.format(first=first, last=last, f=first[0], l=last[0])}@{at}"
        for first, last in _spellings(name)
        for form in REPORTED_FORMATS
        for at in {host, host.removeprefix("www.")}
    }


def opted_out(
    contact: Contact, posting: Posting, is_suppressed: Callable[[PersonKey], bool]
) -> bool:
    """Whether this person opted out, by name or by email alone.

    Someone who gave only an address is known here only by its fingerprint, so the addresses
    beside the name and the ones the usual formats would give it are checked too. That can also
    leave out a colleague who shares the address's name, which is the safe way to be wrong. An
    address in no usual format, and not beside the name, cannot be linked to the person.
    """
    beside = set(EMAIL.findall(f"{contact.role_text} {contact.excerpt}"))
    emails = sorted(beside | _likely_addresses(contact.name, posting.domain))
    company = posting.company or ""
    return any(
        is_suppressed(PersonKey(name=contact.name, company=company, email=email))
        for email in [None, *emails]
    )
