"""Look for signs in cited text that a person no longer works at the company.

Plain word matching. "clear" means the text says so, "unclear" means it only hints. "none" means no
sign was found, not that the person is confirmed to work there.
"""

from __future__ import annotations

import re
from typing import Literal
from urllib.parse import urlsplit

from medici.discovery.evidence import JOB_WORDS, Company

LeftSignal = Literal["none", "unclear", "clear"]
RANK: dict[LeftSignal, int] = {"none": 0, "unclear": 1, "clear": 2}

_HERE = "\ue000"  # stands for the company, so the patterns below need not know its name
_SENTENCE_END = re.compile(r"[.;!?|]\s+|\n")
_FAREWELL = re.compile(
    r"\b(?:farewell|good-?bye|(?:my|his|her|their|'s) last day|last day at|resigned|laid off"
    r"|no longer (?:at|with|works?)|moving on|(?:next|new) chapter)\b"
    rf"|\bafter (?:\w+ ){{1,3}}years? (?:at|with) {_HERE}",
    re.IGNORECASE,
)
_PAST = re.compile(r"\b(?:former|formerly|previous|previously|ex|left|leaving)\b", re.IGNORECASE)
_NOW = re.compile(r"\b(?:now|current|currently|joined|joining|joins)\b", re.IGNORECASE)
_ELSEWHERE = re.compile(
    r"(?:(?i:\bat|\bjoin(?:ed|ing|s))|@)\s+(?:the\s+)?(?P<name>[A-Z][\w&-]*(?:\s+(?:of\s+)?[A-Z]\w*)*)"
)
_STUDY = re.compile(r"\b(?:University|College|Institute|School|Polytechnic|Academy)\b")
_ENDED = re.compile(r"\b(?:19|20)\d\d\s*(?:-|–|—|to)\s*(?:[A-Za-z]{3,9}\.?\s)?(?:19|20)\d\d\b")
_TITLE_PARTS = re.compile(r"\s+[-–—|]\s+|[()]")
# Words in a page's title that say what the page is, or how to address the person.
_PAGE_WORDS = frozenset(
    """
    e email emails mail phone number numbers contact info information profile profiles
    address s she he they her him his hers them theirs at the and
    """.split()
)


def _in_sentence(sentence: str) -> LeftSignal:
    signal: LeftSignal = "none"
    elsewhere = [m for m in _ELSEWHERE.finditer(sentence) if not _STUDY.search(m["name"])]
    past_jobs = 0
    for match in elsewhere:
        before = sentence[: match.start()] + match[0].split()[0]
        if _PAST.search(before):
            past_jobs += 1  # an earlier job somewhere else says nothing about this one
        elif _NOW.search(before):
            return "clear"
        else:
            signal = "unclear"
    for match in _PAST.finditer(sentence):
        rest = sentence[match.end() :]
        here = rest.find(_HERE)
        if here >= 0 and not _NOW.search(rest[:here]) and not _ELSEWHERE.search(rest[:here]):
            return "clear"
        if not past_jobs:
            signal = "unclear"
    return signal


def left_signal(text: str, company: Company) -> LeftSignal:
    marked = company.replace(text, _HERE)
    if _FAREWELL.search(marked):
        return "clear"
    signals: list[LeftSignal] = [_in_sentence(s) for s in _SENTENCE_END.split(marked)]
    if _ENDED.search(marked):
        signals.append("unclear")
    return max(signals, key=RANK.__getitem__)


def rest_names_another_employer(rest: str, role: str, url: str) -> bool:
    """True when what follows a person's name in a title says something that is not their role, a
    word such as "email", or the name of the website itself."""
    host = (urlsplit(url).hostname or "").replace("-", "")
    for part in _TITLE_PARTS.split(rest.casefold().replace(role.casefold(), " ")):
        words = [word for word in re.findall(r"\w+", part) if word not in _PAGE_WORDS]
        if words and "".join(words) not in host:
            return True
    return False


def _another_beside_this_one(title: str, name: str, role: str, url: str, company: Company) -> bool:
    """True for "Name - Other Company | This Company", in either order."""
    host = (urlsplit(url).hostname or "").replace("-", "")
    # The mark is a separator too, so "Other Company, This Company" is looked at in parts.
    for part in _TITLE_PARTS.split(company.replace(title[len(name) :], " | ")):
        words = {w for w in re.findall(r"\w+", part.casefold()) if w not in _PAGE_WORDS}
        if not words or words & JOB_WORDS or role.casefold() in part.casefold():
            continue
        # "LinkedIn Canada" is the site too.
        if not _STUDY.search(part) and not any(len(w) > 3 and w in host for w in words):
            return True
    return False


def title_names_another_employer(
    title: str, name: str, role: str, url: str, company: Company
) -> bool:
    """True for a profile title such as "Name - Other Company | Site"."""
    title = title.strip()
    if not title.startswith(name):
        return False
    if company.is_named_in(title):
        return _another_beside_this_one(title, name, role, url, company)
    parts = re.split(r"\s+[-–—]\s+", title[len(name) :].partition(" | ")[0])[1:]
    return any(role.casefold() not in part.casefold() for part in parts)
