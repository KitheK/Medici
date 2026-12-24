"""Warn about anything in an edited resume that is not in the user's saved facts.

This is for the user's own edits, which are allowed. Model output must still pass the strict
`medici.resume.schema.validate.validate_resume`; these warnings never replace it.

Names, titles, places, dates, tools and skills are compared with the matching saved fact. In a
bullet, only details are checked: numbers, names and tools. Plain rewording is not reported, so a
new claim made only of everyday words is not caught.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

from medici.resume.edit.text import clean, places, unprintable
from medici.resume.schema.facts import (
    EducationEntry,
    EmployerFact,
    ExperienceEntry,
    ProjectEntry,
    ProjectFact,
    ResumeDocument,
    SchoolFact,
    UserFacts,
    allowed_tools,
)
from medici.resume.schema.validate import date_tokens

_SHOWN = 80
_NUMBER = re.compile(r"[$€£]?\d+(?:[.,]\d+)*(?:%|[A-Za-z]+\b)?")
_WORD = re.compile(r"[^\W\d_][\w+#.&'’]*")
_SENTENCE_END = (". ", "! ", "? ", ": ", "; ")
# Tools often typed in lower case. Names that are also everyday words ("go", "spark") are left out:
# those are only noticed when capitalised.
_TOOL_NAMES = frozenset(
    "airflow angular ansible aws azure bash cuda django docker excel fastapi figma flask gcp git "
    "github graphql hadoop java javascript jenkins jira kafka kotlin kubernetes linux matlab "
    "mongodb mysql numpy pandas php postgres postgresql pytorch python redis sql sqlite "
    "tableau tensorflow terraform typescript vue".split()
)


def check_edits(doc: ResumeDocument, facts: UserFacts) -> list[str]:
    """Return warnings to show, each `<place>: <what is wrong>.`, in the order of the resume."""
    known = _Vocabulary(facts)
    warnings: list[str] = []
    for n, entry in enumerate(doc.education, 1):
        warnings += _best(
            _education(f"Education {n}", entry, fact)
            for fact in (*(s for s in facts.schools if _same(s.name, entry.school)), None)
        )
    for n, entry in enumerate(doc.experience, 1):
        here = f"Experience {n}"
        warnings += _best(
            _experience(here, entry, fact)
            for fact in (*(e for e in facts.employers if _same(e.name, entry.employer)), None)
        )
        warnings += _bullets(here, entry.bullets, known)
    for n, entry in enumerate(doc.projects, 1):
        here = f"Project {n}"
        warnings += _best(
            _project(here, entry, fact, facts)
            for fact in (*(p for p in facts.projects if _same(p.name, entry.name)), None)
        )
        warnings += _bullets(here, entry.bullets, known)
    tools = allowed_tools(facts)
    for n, skill in enumerate(doc.skills, 1):
        warnings += _field(f"Skill {n}", skill, tools)
    warnings += _each("Certificate", doc.certificates, facts.certificates)
    warnings += _each("Spoken language", doc.spoken_languages, facts.spoken_languages)
    for place, text in places(doc):
        warnings += [f'{place}: "{ch}" cannot be printed in the PDF.' for ch in unprintable(text)]
    return warnings


def _best(options: Iterable[list[str]]) -> list[str]:
    """The saved fact that fits best: someone may have held two jobs at one employer."""
    return min(options, key=len)


def _education(here: str, entry: EducationEntry, fact: SchoolFact | None) -> list[str]:
    texts = (entry.school, entry.degree, entry.dates, entry.location or "")
    texts += (*entry.awards, *entry.courses)
    return [
        *_name(f"{here}, school", texts, fact is not None),
        *_field(f"{here}, degree", entry.degree, _values(fact and fact.degree)),
        *_dates(f"{here}, dates", entry.dates, fact),
        *_field(f"{here}, location", entry.location, _values(fact and fact.location)),
        *_each(f"{here}, award", entry.awards, fact.awards if fact else ()),
        *_each(f"{here}, course", entry.courses, fact.courses if fact else ()),
    ]


def _experience(here: str, entry: ExperienceEntry, fact: EmployerFact | None) -> list[str]:
    texts = (entry.employer, entry.title, entry.dates, entry.location or "", *entry.bullets)
    return [
        *_name(f"{here}, employer", texts, fact is not None),
        *_field(f"{here}, title", entry.title, _values(fact and fact.title)),
        *_dates(f"{here}, dates", entry.dates, fact),
        *_field(f"{here}, location", entry.location, _values(fact and fact.location)),
    ]


def _project(
    here: str, entry: ProjectEntry, fact: ProjectFact | None, facts: UserFacts
) -> list[str]:
    texts = (entry.name, entry.dates, *entry.tools, *entry.bullets)
    # As in the strict validator: a project that lists its tools allows only those.
    tools = frozenset(fact.tools) if fact and fact.tools else allowed_tools(facts)
    warnings = [
        *_name(f"{here}, name", texts, fact is not None),
        *_dates(f"{here}, dates", entry.dates, fact),
        *_field(f"{here}, link", entry.link, _values(fact and fact.link)),
    ]
    for m, tool in enumerate(entry.tools, 1):
        warnings += _field(f"{here}, tool {m}", tool, tools)
    return warnings


def _name(place: str, texts: Sequence[str], known: bool) -> list[str]:
    if known and clean(texts[0]):
        return []
    if clean(texts[0]):
        return [_missing(place, texts[0])]
    return [f"{place}: this is empty."] if any(clean(text) for text in texts) else []


def _field(place: str, text: str | None, saved: Iterable[str]) -> list[str]:
    if not clean(text or "") or any(_same(text or "", value) for value in saved):
        return []
    return [_missing(place, text or "")]


def _each(place: str, texts: Sequence[str], saved: Sequence[str]) -> list[str]:
    return [w for n, text in enumerate(texts, 1) for w in _field(f"{place} {n}", text, saved)]


def _dates(
    place: str, text: str, fact: EmployerFact | SchoolFact | ProjectFact | None
) -> list[str]:
    typed = date_tokens(clean(text))
    # "Present" and "Expected May 2028" are how a current job and a coming end date are shown.
    end = fact and getattr(fact, "shown_end", fact.end)
    if end and fact and fact.end and clean(end).casefold() not in map(str.casefold, typed):
        end = fact.end
    saved = [clean(d).casefold() for d in (fact and fact.start, end) if d]
    unknown = [token for token in typed if token.casefold() not in saved]
    if unknown:
        return [_missing(place, token) for token in unknown]
    # Each date is real, but they must also be in order and used once: not "2022 -- 2022".
    rest = iter(saved)
    if all(token.casefold() in rest for token in typed):
        return []
    return [f'{place}: "{_shorten(text)}" does not match your saved dates.']


def _bullets(here: str, bullets: Sequence[str], known: _Vocabulary) -> list[str]:
    return [
        _missing(f"{here}, bullet {m}", detail)
        for m, bullet in enumerate(bullets, 1)
        for detail in known.new_details(bullet)
    ]


class _Vocabulary:
    """Every word and number in the user's facts."""

    def __init__(self, facts: UserFacts) -> None:
        texts = [*facts.tools, *facts.certificates, *facts.spoken_languages]
        for employer in facts.employers:
            texts += [employer.name, employer.title or "", employer.location or ""]
            texts += [employer.start or "", employer.end or "", *employer.bullets]
        for school in facts.schools:
            texts += [school.name, school.degree or "", school.location or ""]
            texts += [school.start or "", school.end or "", *school.awards, *school.courses]
        for project in facts.projects:
            texts += [project.name, project.start or "", project.end or ""]
            texts += [*project.tools, *project.bullets]
        self._words = {_fold(m[0]) for t in texts for m in _WORD.finditer(clean(t))}
        self._numbers = {m[0].casefold() for t in texts for m in _NUMBER.finditer(clean(t))}

    def new_details(self, bullet: str) -> list[str]:
        text = clean(bullet)
        found: list[tuple[int, str]] = []
        for match in _NUMBER.finditer(text):
            inside_word = match.start() > 0 and (text[match.start() - 1].isalnum())
            if not inside_word and match[0].casefold() not in self._numbers:
                found.append((match.start(), match[0]))
        for match in _WORD.finditer(text):
            if match.start() > 0 and text[match.start() - 1].isdigit():
                continue  # the unit of a number, checked with it
            word = _trim(match[0])
            if _fold(word) in self._words or word in ("I", "I'm", "I’m"):
                continue
            before = text[: match.start()].rstrip("\"'“‘([-•")
            starts = not before.strip() or before.endswith(_SENTENCE_END)
            if _is_detail(word, starts_sentence=starts):
                found.append((match.start(), word))
        return list(dict.fromkeys(item for _, item in sorted(found)))


def _is_detail(word: str, *, starts_sentence: bool) -> bool:
    if word.casefold() in _TOOL_NAMES or any(ch.isupper() or ch in "+#" for ch in word[1:]):
        return True
    return word[0].isupper() and not starts_sentence


def _trim(word: str) -> str:
    word = word.rstrip(".&'’")
    return word[:-2] if word.endswith(("'s", "’s")) else word


def _fold(word: str) -> str:
    return _trim(word).casefold()


def _same(a: str, b: str) -> bool:
    return clean(a).casefold() == clean(b).casefold()


def _values(value: str | None) -> tuple[str, ...]:
    return (value,) if value else ()


def _missing(place: str, text: str) -> str:
    return f'{place}: "{_shorten(text)}" is not in your saved facts.'


def _shorten(text: str) -> str:
    text = clean(text)
    return text if len(text) <= _SHOWN else text[: _SHOWN - 1] + "…"
