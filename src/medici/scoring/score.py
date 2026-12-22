"""Rank the people found on a company site against one posting.

The rules are plain word matching, so every choice can be explained from the role text and the
posting. Labels and confidence are guesses: show them as "suspected".
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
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
    r"\b(engineer|engineering manager|developer|programmer|architect|designer|scientist"
    r"|product manager)\b"
)

_SAME_WORD = {
    "engineering": "engineer",
    "engineers": "engineer",
    "developer": "engineer",
    "developers": "engineer",
    "programmer": "engineer",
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
})


@dataclass(frozen=True, slots=True)
class ScoredContact:
    contact: Contact
    label: Label
    confidence: Confidence


# Sorts better matches higher: recruiter first, then confidence, then shared words.
_Rank = tuple[bool, bool, int, int, int, int]


def _fold(text: str | None) -> str:
    """Lower-case, drop accents and collapse spaces, so spellings of one name compare equal."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(plain.casefold().split())


def _words(text: str | None) -> set[str]:
    found = re.findall(r"[^\W_]+", _fold(text))
    return {_SAME_WORD.get(w, w) for w in found} - _IGNORED_WORDS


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


def _score(contact: Contact, posting: Posting) -> tuple[_Rank, ScoredContact] | None:
    """Label one mention of a person, or return None when nothing links them to the posting."""
    role = _words(contact.role_text)
    company = _words(posting.company)
    team = (_words(posting.team_text) - company) & role
    shared = team | ((_words(posting.title) - company) & role)
    team_specific = team - _JOB_WORDS
    named = _is_named(contact.name, posting)

    label: Label = "recruiter"
    confidence = _recruiter_confidence(contact.role_text)
    if confidence is None:
        label = "team"
        if team_specific and shared & _JOB_WORDS:
            confidence = "high"
        elif shared - _JOB_WORDS:
            confidence = "medium"
        elif shared:
            confidence = "low"
    if named:
        confidence = "high"
    if confidence is None:
        return None
    rank = (
        label == "recruiter",
        named,
        _CONFIDENCE_RANK[confidence],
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
) -> list[ScoredContact]:
    """Return at most one suspected recruiter and two suspected team members, best first.

    Suppressed people are dropped before anything else. If one mention of a person is suppressed,
    every contact with that name is dropped. Errors from ``is_suppressed`` are not caught, so a
    failed check shows nobody. People with no link to the posting are left out.
    """
    suppressed = {_fold(c.name) for c in contacts if is_suppressed(c)}

    best: dict[str, tuple[_Rank, ScoredContact]] = {}
    for contact in contacts:
        person = _fold(contact.name)
        if person in suppressed:
            continue
        scored = _score(contact, posting)
        if scored and (person not in best or scored[0] > best[person][0]):
            best[person] = scored

    ranked = sorted(best.values(), key=lambda item: item[0], reverse=True)
    return apply_cap(scored for _rank, scored in ranked)
