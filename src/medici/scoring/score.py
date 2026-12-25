"""Rank the people found on a company site against one posting.

The rules are plain word matching, so every choice can be explained from the role text and the
posting. Labels and confidence are guesses: show them as "suspected".
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from medici.contacts.models import Contact
from medici.posting.models import Posting
from medici.scoring.cap import apply_cap

Label = Literal["recruiter", "team"]
Confidence = Literal["high", "medium", "low"]

_CONFIDENCE_RANK = {"high": 2, "medium": 1, "low": 0}

_EXPLICIT_RECRUITER = re.compile(r"\b(recruiters?|sourcers?|talent (acquisition|sourcing))\b")
_RECRUITING = re.compile(r"\b(recruiting|recruitment|talent|staffing)\b")
_HR = re.compile(r"\b(hr|human resources|people (operations|ops|partner|team))\b")
# People who build recruiting or HR products are not recruiters.
_BUILDER = re.compile(
    r"\b(engineer|engineering manager|software development|developer|programmer|architect"
    r"|designer|scientist|product manager)\b"
)

_TECH_LEAD = re.compile(
    r"\b(cto|chief (technology|technical) officer|engineering (director|vp)"
    r"|([es]?vp|vice president|head|director),? (of )?(software |product )?"
    r"(engineering|software|technology))\b"
)
_NOT_THE_LEAD = re.compile(r"\b(assistant|former|formerly|ex|office of)\b")
_NAMES_A_MANAGER = re.compile(
    r"\b(?:(?:led|managed|headed|run) by|report(?:s|ing)? to) (\w[\w'-]* \w[\w'-]*)", re.IGNORECASE
)
# "Development" that has nothing to do with building software.
_OTHER_DEVELOPMENT = re.compile(
    r"\b(business|corporate|sales|partnerships?|people|talent|career|leadership|professional"
    r"|organizational|fund|learning (?:and|&)|training (?:and|&)) develop(?:ment|ers?)\b"
)

_SAME_WORD = {
    "engineering": "engineer",
    "engineers": "engineer",
    "developer": "engineer",
    "developers": "engineer",
    "development": "engineer",
    "programmer": "engineer",
    "programmers": "engineer",
    "programming": "engineer",
    "sde": "engineer",
    "swe": "engineer",
    "design": "designer",
    "designers": "designer",
    "science": "scientist",
    "scientists": "scientist",
}
# Say what kind of job it is, but not which team.
_JOB_WORDS = frozenset({
    "engineer", "software", "designer", "scientist", "analyst", "writer", "product", "technical",
})
# Say nothing about the job or the team.
_IGNORED_WORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "building", "by", "for", "from", "group", "in",
    "is", "join", "led", "of", "on", "or", "our", "reporting", "squad", "team", "teams", "that",
    "the", "this", "to", "we", "will", "with", "work", "working", "you", "your",
    "associate", "chief", "director", "head", "intern", "internship", "junior", "lead", "leader",
    "manager", "member", "principal", "senior", "staff", "vp",
    "co", "coop", "grad", "graduate", "new", "op", "student", "hybrid", "remote",
    "fall", "spring", "summer", "term", "winter",
})


@dataclass(frozen=True, slots=True)
class ScoredContact:
    contact: Contact
    label: Label
    confidence: Confidence


# Sorts better matches higher; see the end of _score for the order.
_Rank = tuple[bool, bool, int, bool, bool, int, int, int]


def _fold(text: str | None) -> str:
    """Lower-case, drop accents and collapse spaces, so spellings of one name compare equal."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(plain.casefold().split())


def _words(text: str | None) -> set[str]:
    found = re.findall(r"[^\W_]+", _OTHER_DEVELOPMENT.sub(r"\1", _fold(text)))
    return {_SAME_WORD.get(w, w) for w in found if not w.isdigit()} - _IGNORED_WORDS


def _is_named(name: str, posting: Posting) -> bool:
    """Return True when the posting itself names this person."""
    person = _fold(name)
    if not person:
        return False
    if person == _fold(posting.named_contact):
        return True
    # A single word such as "Will" or "Grace" is too likely to be ordinary text.
    if " " not in person:
        return False
    fields = (posting.named_contact, posting.title, posting.team_text)
    text = " | ".join(_fold(field) for field in fields)
    return re.search(rf"(?<!\w){re.escape(person)}(?!\w)", text) is not None


def _recruiter_confidence(role_text: str) -> Confidence | None:
    """Return how clearly the role is a recruiting one, or None when it is not."""
    role = _fold(role_text)
    if _EXPLICIT_RECRUITER.search(role):
        return "high"
    if _BUILDER.search(role):
        return None
    if _RECRUITING.search(role):
        return "medium"
    return "low" if _HR.search(role) else None


def _names_a_manager(posting: Posting) -> bool:
    """Return True when the posting says which person leads the team."""
    for name in _NAMES_A_MANAGER.findall(posting.team_text or ""):
        first, last = name.split()
        # "Engineering Manager" is a job title; both words of a name are left after filtering.
        if first[0].isupper() and last[0].isupper() and len(_words(name) - _JOB_WORDS) >= 2:
            return True
    return False


def _wants_tech_lead(posting: Posting) -> bool:
    """Return True for an engineering posting that does not name its manager."""
    words = _words(posting.title)
    return ("engineer" in words or words == {"software"}) and not _names_a_manager(posting)


def _is_tech_lead(role_text: str) -> bool:
    role = _fold(role_text)
    return bool(_TECH_LEAD.search(role)) and not _NOT_THE_LEAD.search(role)


def _score(
    contact: Contact, posting: Posting, *, on_company_site: bool
) -> tuple[_Rank, ScoredContact] | None:
    """Label one mention of a person, or return None when nothing links them to the posting."""
    role = _words(contact.role_text)
    company = _words(posting.company)
    team = (_words(posting.team_text) - company) & role
    shared = team | ((_words(posting.title) - company) & role)
    team_specific = team - _JOB_WORDS
    named = _is_named(contact.name, posting)

    tech_lead = False
    label: Label = "recruiter"
    confidence = _recruiter_confidence(contact.role_text)
    if confidence is None:
        label = "team"
        if team_specific and shared & _JOB_WORDS:
            confidence = "high"
        elif shared - _JOB_WORDS:
            confidence = "medium"
        else:
            tech_lead = _is_tech_lead(contact.role_text) and _wants_tech_lead(posting)
            if shared or tech_lead:
                confidence = "low"
    if named:
        confidence = "high"
    if confidence is None:
        return None
    if confidence == "high" and not on_company_site:
        confidence = "medium"
    rank = (
        label == "recruiter",
        named,
        _CONFIDENCE_RANK[confidence],
        tech_lead,
        on_company_site,
        len(team_specific),
        len(shared),
        -len(role - shared),
    )
    return rank, ScoredContact(contact, label, confidence)


def choose_people(
    posting: Posting,
    contacts: Sequence[Contact],
    *,
    is_suppressed: Callable[[Contact], bool],
    search_contacts: Sequence[Contact] = (),
    doubted: Sequence[Contact] = (),
) -> list[ScoredContact]:
    """Return at most one suspected recruiter and two suspected team members, best first.

    Suppressed people are dropped before anything else. If one mention of a person is suppressed,
    every contact with that name is dropped. Errors from ``is_suppressed`` are not caught, so a
    failed check shows nobody. People with no link to the posting are left out.

    ``contacts`` come from the company's own site and ``search_contacts`` from web search. Someone
    whose only match comes from search is never "high" confidence. A match on the company's site
    is used in preference to a search result for the same person. ``doubted`` are the search
    contacts the model was unsure still work there: their confidence is always "low".
    """
    suppressed = {_fold(c.name) for c in (*contacts, *search_contacts) if is_suppressed(c)}

    best: dict[str, tuple[_Rank, ScoredContact]] = {}
    for source, on_company_site in ((contacts, True), (search_contacts, False)):
        confirmed = frozenset() if on_company_site else frozenset(best)
        for contact in source:
            person = _fold(contact.name)
            if person in suppressed or person in confirmed:
                continue
            scored = _score(contact, posting, on_company_site=on_company_site)
            if scored and not on_company_site and contact in doubted:
                rank, choice = scored
                low = _CONFIDENCE_RANK["low"]
                scored = (*rank[:2], low, *rank[3:]), replace(choice, confidence="low")
            if scored and (person not in best or scored[0] > best[person][0]):
                best[person] = scored

    ranked = sorted(best.values(), key=lambda item: item[0], reverse=True)
    return apply_cap(scored for _rank, scored in ranked)
