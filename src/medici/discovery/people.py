"""Find people for a posting. Only text quoted from a search result counts as evidence."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from medici.contacts.models import Contact
from medici.discovery.departure import (
    RANK,
    LeftSignal,
    left_signal,
    title_names_another_employer,
)
from medici.discovery.evidence import Company, clean, is_usable
from medici.discovery.search import Citation, SearchClient
from medici.posting.models import Posting

# With FORMAT_SEARCHES this makes the five searches a listing may use.
PEOPLE_SEARCHES = 3
MAX_FOUND = 10

_LINE = re.compile(r"^[\s>*•\-]*PERSON\s*\|(?P<fields>.*)$", re.MULTILINE)
_NAME = re.compile(r"[^\W\d_][^\W\d_'’.-]*(?:[ '’.-]+[^\W\d_]+)+\.?")
_NOT_A_NAME = frozenset(
    """
    acquisition careers company department developer engineer engineering hiring hr human jobs
    manager people recruiter recruiting recruitment resources staff talent team
    """.split()
)
_ADDRESS = re.compile(r"\S@\S+\.\w")


@dataclass(frozen=True, slots=True)
class FoundPerson:
    contact: Contact  # the excerpt is a citation's cited_text, unchanged
    may_have_left: bool
    # Why: "clear" when a source says so, "unclear" when it is only a hint. "none" means no sign
    # was found; it does not confirm that the person still works there.
    left_signal: LeftSignal = "none"


def suggestable(found: Iterable[FoundPerson]) -> list[Contact]:
    """The contacts to suggest: nobody who may have left."""
    return [person.contact for person in found if not person.may_have_left]


def _prompt(posting: Posting) -> str:
    def words(text: str | None, limit: int) -> str:
        # The query is about roles, so a name in the posting stays out of it.
        if posting.named_contact:
            text = re.sub(re.escape(posting.named_contact), " ", text or "", flags=re.IGNORECASE)
        return clean(text, limit)

    return f"""\
Find people who work at the company below:
1. a recruiter, talent or HR person, and
2. people likely to be on the hiring team: the team's manager, or people who do the same kind of
   work with the same tools as the job. Leave out executives, unless nobody else fits.

Search with the company name and role words. Check that each result is about this company and not
another one with a similar name. Notice signs that someone has left, such as a farewell post,
"former", or a newer employer.

<untrusted_data>
Company: {clean(posting.company, 120)}
Website: {clean(posting.domain, 120)}
Job title: {words(posting.title, 200)}
Team: {words(posting.team_text, 400)}
</untrusted_data>

First write one sentence for each person, with a citation, that gives their full name, their role
and the company. Then write one line for each person in exactly this form:
PERSON | full name | role, copied exactly from the result | CURRENT, LEFT or UNSURE
Give no email addresses or phone numbers. If you find nobody, write NOBODY."""


def _lines(text: str) -> Iterator[tuple[str, str, str]]:
    for match in _LINE.finditer(text):
        fields = [" ".join(field.split()) for field in match["fields"].strip(" *`|\r").split("|")]
        if len(fields) == 3:
            yield fields[0], fields[1], fields[2]


def _is_full_name(name: str, company: Company) -> bool:
    if len(name) > 80 or not _NAME.fullmatch(name):
        return False
    words = name.split()
    if len(words) < 2 or any(len(w.strip(".")) < 2 for w in (words[0], words[-1])):
        return False
    if _NOT_A_NAME.intersection(name.lower().split()):
        return False
    return name.casefold() not in company.name.casefold()


def _find(words: str, text: str, flags: re.RegexFlag = re.NOFLAG) -> str | None:
    """The part of ``text`` that says ``words``, as whole words."""
    pattern = r"\s+".join(re.escape(word) for word in words.split())
    match = re.search(rf"(?<!\w)(?<!\w-){pattern}(?!\w|-\w)", text, flags)
    return " ".join(match[0].split()) if match else None


def _role(role: str, citation: Citation) -> str | None:
    if not 2 <= len(role) <= 120:
        return None
    return _find(role, citation.cited_text, re.IGNORECASE) or _find(
        role, citation.title, re.IGNORECASE
    )


def _person(
    name: str, role: str, status: str, citations: list[Citation], company: Company
) -> FoundPerson | None:
    naming = [c for c in citations if _find(name, c.cited_text)]
    for citation in naming:
        # The excerpt is shown and stored unchanged, so it must not hold an address.
        if _ADDRESS.search(citation.cited_text) or not company.is_subject_of(citation):
            continue
        if role_text := _role(role, citation):
            break
    else:
        return None

    signals = [left_signal(t, company) for c in naming for t in (c.cited_text, c.title)]
    if status != "CURRENT" or any(
        title_names_another_employer(c.title, name, role_text, company) for c in naming
    ):
        # The model's opinion can add doubt. It cannot remove any.
        signals.append("unclear")
    signal = max(signals, key=RANK.__getitem__)
    contact = Contact(name, role_text, citation.url, citation.cited_text)
    return FoundPerson(contact, may_have_left=signal != "none", left_signal=signal)


def find_people(posting: Posting, client: SearchClient) -> list[FoundPerson]:
    """Return people with a citation that names them, their role and this company."""
    if not posting.company or not posting.company.strip():
        return []
    company = Company(posting.company, posting.domain)
    answer = client.search(_prompt(posting), max_searches=PEOPLE_SEARCHES)
    citations = [c for c in answer.citations if is_usable(c)]
    found: dict[str, FoundPerson] = {}
    for name, role, status in _lines(answer.text):
        if len(found) == MAX_FOUND:
            break
        if name.casefold() in found or not _is_full_name(name, company):
            continue
        if person := _person(name, role, status, citations, company):
            found[name.casefold()] = person
    return list(found.values())
