"""Find people for a posting. Only text quoted from a search result counts as evidence."""

from __future__ import annotations

import logging
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from medici.contacts.models import Contact
from medici.discovery.departure import (
    RANK,
    LeftSignal,
    left_signal,
    rest_names_another_employer,
    title_names_another_employer,
)
from medici.discovery.evidence import QUOTE_LIMIT, Company, clean, is_usable, passages
from medici.discovery.search import Citation, SearchClient
from medici.posting.models import Posting

logger = logging.getLogger(__name__)

# With FORMAT_SEARCHES this makes the five searches a listing may use.
PEOPLE_SEARCHES = 3
MAX_FOUND = 10
_MAX_MENTIONS = 20  # of one person in one text

# Models number, bullet, quote and embolden lines, whatever they are asked.
_LINE = re.compile(
    r"^[ \t>*•\-|`]*(?:\d{1,2}[.)][ \t*`]*)?PERSON[ \t*`]*\|(?P<fields>.*)$", re.MULTILINE
)
_NOBODY = re.compile(r"\bNOBODY\b")
_NAME = re.compile(r"[^\W\d_][^\W\d_'’.-]*(?:[ '’.-]+[^\W\d_]+)+\.?")
_NOT_A_NAME = frozenset(
    """
    acquisition careers company department developer engineer engineering hiring hr human jobs
    manager people recruiter recruiting recruitment resources staff talent team
    """.split()
)
_ADDRESS = re.compile(r"\S@\S+\.\w")
# What may follow a name at the start of a page's title when the page is about that one person.
_ONE_PERSON = re.compile(
    r"\s*(?:$|[|(]|['’]s\b|,?\s*(?:e-?mail|phone|contact|profile)\b)|\s+[-–—]\s", re.IGNORECASE
)
# Such a page may also quote other people.
_OTHER_PEOPLE = re.compile(
    r"\b(?:also viewed|(?:similar|other) (?:people|profiles)|colleagues?|co-?workers?"
    r"|people (?:at|named|with|you))\b",
    re.IGNORECASE,
)
_NAME_LIKE = r"[^\W\d_a-z][\w'’-]+(?:\s+[^\W\d_a-z]\.?)?\s+[^\W\d_a-z][\w'’-]+"
_NAME_BEFORE = re.compile(rf"({_NAME_LIKE})\s*(?:[,|:(–—-]|\bis\b)?\s*(?:(?:an?|the|our)\s+)?$")
_NAME_AFTER = re.compile(rf"\s*(?::|\b(?:is|named|called)\b)?\s*({_NAME_LIKE})")
_HERE = "\ue000"  # stands for the company
_NAME_BEFORE_HERE = re.compile(
    rf"(?<![\w'’-])(?=({_NAME_LIKE})\s*[,|:(@–—-]?\s*(?:(?:at|of|from|with)\s+)?{_HERE})"
)
_NAME_AFTER_HERE = re.compile(rf"{_HERE}(?:['’]s|\s*:)\s*({_NAME_LIKE})")
_NAME_AND_VERB = re.compile(
    rf"(?<![\w'’-])(?=({_NAME_LIKE})\s+(?!(?:as|its|plus|across)\b)[a-z]+(?:s|ed)\b)"
)
# What is logged about the people proposed, in this order: why each was dropped, and "model_unsure"
# for those suggested with low confidence. Counted, never named.
_REASONS = (
    "may_have_left",
    "model_unsure",
    "not_a_full_name",
    "not_named",
    "address_in_quote",
    "other_company",
    "role_not_found",
)


@dataclass(frozen=True, slots=True)
class FoundPerson:
    # The excerpt is a citation's cited_text, unchanged, or a passage of a long one, copied exactly.
    # When only the page's title names the person, the title comes first, on a line of its own.
    contact: Contact
    may_have_left: bool
    # Why: "clear" when a source says so, "unclear" when it is only a hint. "none" means no sign
    # was found; it does not confirm that the person still works there.
    left_signal: LeftSignal = "none"
    only_the_model_doubts: bool = False  # no sign in the source itself


def suggestable(found: Iterable[FoundPerson]) -> list[Contact]:
    """The contacts to suggest: nobody who may have left."""
    return [person.contact for person in found if not person.may_have_left]


def doubted(found: Iterable[FoundPerson]) -> list[Contact]:
    """Of those, the ones the model was unsure about. Show them with low confidence."""
    return [p.contact for p in found if p.only_the_model_doubts and not p.may_have_left]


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

You have up to {PEOPLE_SEARCHES} searches. Use them all, unless you already have both kinds:
- First the company name with "recruiter" or "talent acquisition".
- Then the company name with the kind of work the job is, such as "software engineer".
- Then other words for whoever is still missing, such as "HR", "campus recruiter" or "team lead".
The best results are about one person: a public professional profile, a contact directory's page
about them, a team page or a hiring post. Job adverts rarely name anyone.

Check that each result is about this company and not another one with a similar name. Notice signs
that someone has left, such as a farewell post, "former", or a newer employer.

<untrusted_data>
Company: {clean(posting.company, 120)}
Website: {clean(posting.domain, 120)}
Job title: {words(posting.title, 200)}
Team: {words(posting.team_text, 400)}
</untrusted_data>

First write one sentence for each person that gives their full name, their role and the company, and
cite one result for it. Only that result's title and a quoted passage are kept as proof. The passage
is copied from the result's own text, never from your words, and is often cut at 150 characters. So
the title or the quoted passage must show the person's full name, and together they must show the
role and the company. If several results name someone, cite the one that shows the most. Leave out
anyone whose name you cannot cite this way.

Then write one line for each person you cited, up to {MAX_FOUND}, in exactly this form, with no
numbering, bold text or links:
PERSON | full name | role, copied exactly from the cited result, without the company | status
The status is one word: CURRENT, LEFT or UNSURE.
Write CURRENT when a result shows them in this role and nothing says that they left. Write
UNSURE only when results disagree, or the result is clearly old.
Give no email addresses or phone numbers. If you find nobody, write only NOBODY."""


def _lines(text: str) -> Iterator[tuple[str, str, str]]:
    for match in _LINE.finditer(text):
        fields = [
            " ".join(field.split()).strip(" *`")
            for field in match["fields"].strip(" *`|\r").split("|")
        ]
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


def _spans(
    words: str, text: str, flags: re.RegexFlag = re.NOFLAG
) -> list[tuple[int, int]]:
    """Where ``text`` says ``words``, as whole words."""
    pattern = r"\s+".join(re.escape(word) for word in words.split())
    found = re.finditer(rf"(?<!\w)(?<!\w-){pattern}(?!\w|-\w)", text, flags)
    return [match.span() for match in found if match[0]]


def _find(words: str, text: str, flags: re.RegexFlag = re.NOFLAG) -> str | None:
    """The part of ``text`` that says ``words``."""
    spans = _spans(words, text, flags)
    return " ".join(text[slice(*spans[0])].split()) if spans else None


def _role(role: str, citation: Citation) -> str | None:
    if not 2 <= len(role) <= 120:
        return None
    return _find(role, citation.cited_text, re.IGNORECASE) or _find(
        role, citation.title, re.IGNORECASE
    )


def _names_a_colleague(role: str, cited: str, company: Company) -> bool:
    """True when what looks like a person's name stands right beside the role or the company in the
    quote, or does something: "Shay Alder works at"."""
    text = " ".join(cited.split())
    beside = [found[1] for found in _NAME_AND_VERB.finditer(text)]
    if match := re.search(re.escape(role), text, re.IGNORECASE):
        before, after = text[: match.start()], text[match.end() :]
        beside += [f[1] for f in (_NAME_BEFORE.search(before), _NAME_AFTER.match(after)) if f]
    marked = company.replace(text, _HERE)
    for found in (*_NAME_BEFORE_HERE.finditer(marked), *_NAME_AFTER_HERE.finditer(marked)):
        # After the role in the same sentence it is a department: "Recruiter, Capital Markets at".
        sentence = re.split(r"[.;!?|]\s", marked[: found.start(1)])[-1]
        if role.casefold() not in sentence.casefold():
            beside.append(found[1])
    return any(_is_full_name(name, company) for name in beside)


def _is_their_page(
    name: str, role: str, citation: Citation, company: Company, others: Iterable[str]
) -> bool:
    """True when the title says the page is about this one person, and the quote names nobody else
    the model proposed. The quote itself need not repeat the name: directories often do not."""
    title, cited = citation.title.strip(), citation.cited_text
    if not title.startswith(name) or not _ONE_PERSON.match(title, len(name)):
        return False
    if _ADDRESS.search(title) or _OTHER_PEOPLE.search(cited):
        return False
    if not company.is_named_in(title) and rest_names_another_employer(
        title[len(name) :], role, citation.url
    ):
        return False
    return not any(_find(other, f"{title}\n{cited}") for other in others)


def _is_beside(role: str, text: str, company: Company) -> bool:
    """True when the company stands right after the role, and nothing is said about it."""
    beside = rf"{re.escape(role)}\W*(?:\b(?:at|for|of|with)\s+)?{_HERE}\s*(?:[\n,.;|·•(]|$)"
    return bool(re.search(beside, company.replace(text, _HERE), re.IGNORECASE))


def _proofs(
    name: str, role: str, citation: Citation, company: Company, others: Iterable[str]
) -> list[Citation]:
    """The citation itself when it is as short as a quote. Otherwise the passages of it that could
    be shown as proof of this person: first those that show the most, then the shortest."""
    text = citation.cited_text
    if len(text) <= QUOTE_LIMIT:
        return [citation]
    # Without the name in the text, the page's title names them: look for their role.
    wanted = _spans(name, text) or _spans(role, text, re.IGNORECASE) or [(0, 0)]
    by_page = company.is_subject_of(Citation(citation.url, citation.title, ""))
    proofs = []
    for found in passages(text, wanted[:_MAX_MENTIONS]):
        for count, (passage, with_next_line) in enumerate(found):
            if count and any(_find(other, passage) for other in others):
                break
            added = company.is_named_in(passage) and not company.is_named_in(found[0][0])
            if added and not by_page and not _is_beside(role, passage, company):
                continue  # "Larkspur is hiring" after someone's job does not make it their employer
            # In a list, a line without a name beside it may belong to the person above or below.
            around = with_next_line if count else passage
            for start, end in reversed(_spans(name, around)):
                around = f"{around[:start]}they{around[end:]}"
            if not _OTHER_PEOPLE.search(around) and not _names_a_colleague(role, around, company):
                proofs.append(Citation(citation.url, citation.title, passage))

    def missing(proof: Citation) -> int:
        shown = proof.cited_text
        return (not _find(role, shown, re.IGNORECASE)) + (not company.is_named_in(shown))

    return sorted(proofs, key=lambda proof: (missing(proof), len(proof.cited_text)))


def _person(
    name: str,
    role: str,
    status: str,
    citations: list[Citation],
    company: Company,
    others: Iterable[str] = (),
) -> FoundPerson | str:
    """The person, or which of ``_REASONS`` rules them out."""
    quoted = [c for c in citations if _find(name, c.cited_text)]
    theirs = [
        c for c in citations if c not in quoted and _is_their_page(name, role, c, company, others)
    ]
    naming = quoted + theirs
    furthest = _REASONS.index("not_named")
    # Evidence is only the passage that will be shown, so the name, role and company must be in it
    # or in the title. A name in one place and a role in another could be two people.
    proofs = ((c, p) for c in naming for p in _proofs(name, role, c, company, others))
    for citation, proof in proofs:
        # The excerpt is shown and stored unchanged, so it must not hold an address.
        if _ADDRESS.search(proof.cited_text):
            reason = "address_in_quote"
        elif not company.is_subject_of(proof):
            reason = "other_company"
        elif (role_text := _role(role, proof)) and not (
            citation in theirs and _names_a_colleague(role_text, citation.cited_text, company)
        ):
            break
        else:
            reason = "role_not_found"
        furthest = max(furthest, _REASONS.index(reason))
    else:
        return _REASONS[furthest]

    # All of the text is searched for signs of leaving, not only the passage.
    signals = [left_signal(t, company) for c in naming for t in (c.cited_text, c.title)]
    if any(title_names_another_employer(c.title, name, role_text, c.url, company) for c in naming):
        signals.append("unclear")
    signal = max(signals, key=RANK.__getitem__)
    # The model's opinion can add doubt. It cannot remove any. "UNSURE" is not a sign: a search
    # result can rarely show that someone still works there. "LEFT", or anything else, is one.
    word = status.upper()
    only_the_model = signal == "none" and not word.startswith("CURRENT")
    if only_the_model and not word.startswith("UNSURE"):
        signal = "unclear"
    excerpt = proof.cited_text
    if citation in theirs:
        excerpt = f"{citation.title.strip()}\n{excerpt}"
    contact = Contact(name, role_text, citation.url, excerpt)
    return FoundPerson(
        contact,
        may_have_left=signal != "none",
        left_signal=signal,
        only_the_model_doubts=only_the_model,
    )


def find_people(posting: Posting, client: SearchClient) -> list[FoundPerson]:
    """Return people with a citation that names them, their role and this company."""
    if not posting.company or not posting.company.strip():
        return []
    company = Company(posting.company, posting.domain)
    answer = client.search(_prompt(posting), max_searches=PEOPLE_SEARCHES)
    citations = [c for c in answer.citations if is_usable(c)]
    lines = list(_lines(answer.text))
    names = {name for name, _, _ in lines if _is_full_name(name, company)}
    found: dict[str, FoundPerson] = {}
    counts: Counter[str] = Counter()
    for name, role, status in lines:
        if len(found) == MAX_FOUND:
            break
        if name.casefold() in found:
            continue
        if name not in names:
            counts["not_a_full_name"] += 1
            continue
        person = _person(name, role, status, citations, company, names - {name})
        if isinstance(person, str):
            counts[person] += 1
            continue
        found[name.casefold()] = person
        if person.may_have_left:
            counts["may_have_left"] += 1
        elif person.only_the_model_doubts:
            counts["model_unsure"] += 1
    logger.info(
        "people search citations=%d proposed=%d suggestable=%d "
        + " ".join(f"{reason}=%d" for reason in _REASONS)
        + " unreadable_answer=%d",
        len(citations),
        len(lines),
        len(suggestable(found.values())),
        *(counts[reason] for reason in _REASONS),
        not lines and not _NOBODY.search(answer.text),
    )
    return list(found.values())
