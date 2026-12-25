"""Mark which of the user's facts share words with a posting. The rule for a level is `_level`."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from medici.resume.relevance.words import MAX_LINE, Reading, Term, Vocabulary, stem
from medici.resume.schema.facts import ResumeDocument, UserFacts

MAX_LEAVE_OUT = 3
_SHOWN = 90  # characters of a point quoted back to its writer


@dataclass(frozen=True, slots=True)
class PointFit:
    index: int
    level: str  # "strong", "some" or "none"
    matched: tuple[str, ...]
    weight: int  # to put points in order; never shown


@dataclass(frozen=True, slots=True)
class ItemFit:
    section: str  # "education", "experience" or "projects"
    index: int
    name: str
    level: str
    matched: tuple[str, ...]
    points: tuple[PointFit, ...]


@dataclass(frozen=True, slots=True)
class Fit:
    basis: str  # "description", or "title" when the posting has no description
    asked: tuple[tuple[str, bool], ...]  # each skill the posting names, and if the user has it
    items: tuple[ItemFit, ...]  # in the order of the user's own lists

    def to_dict(self) -> dict[str, Any]:
        """The answer agreed in docs/resume-plan.md."""
        return {
            "basis": self.basis,
            "asked": [{"skill": skill, "have": have} for skill, have in self.asked],
            "items": [
                {
                    "section": item.section,
                    "index": item.index,
                    "name": item.name,
                    "level": item.level,
                    "matched": list(item.matched),
                    "points": [
                        {"index": p.index, "level": p.level, "matched": list(p.matched)}
                        for p in item.points
                    ],
                }
                for item in self.items
            ],
        }


@dataclass(frozen=True, slots=True)
class _Entry:
    section: str
    index: int
    name: str
    lines: tuple[str, ...]  # what is compared besides the points
    tools: tuple[str, ...]
    points: tuple[str, ...]


def has_facts(facts: UserFacts | None) -> bool:
    """Whether there is anything to compare. Contact details alone are not compared."""
    return facts is not None and bool(
        facts.employers or facts.schools or facts.projects or facts.tools
    )


def compare(facts: UserFacts, *, title: str, description: str | None, company: str = "") -> Fit:
    """Compare a posting with the user's facts. Contact details and links are never read.

    Names of schools and employers are not compared either: they say where, not what.
    """
    entries = [
        *(
            _Entry("education", n, one.name, (one.degree or "", *one.awards), (), one.courses)
            for n, one in enumerate(facts.schools)
        ),
        *(
            _Entry("experience", n, one.name, (one.title or "",), (), one.bullets)
            for n, one in enumerate(facts.employers)
        ),
        *(
            _Entry("projects", n, one.name, (one.name,), one.tools, one.bullets)
            for n, one in enumerate(facts.projects)
        ),
    ]
    return _compare(entries, facts.tools, title, description or "", company)


def could_leave_out(
    resume: ResumeDocument, *, title: str, description: str | None, company: str = ""
) -> list[str]:
    """The points of a resume that share least with the posting, for the user to choose from.

    Each starts with its place as the editor names it. Nothing is removed here.
    """
    entries = [
        *(
            _Entry("Experience", n, one.employer, (one.title,), (), one.bullets)
            for n, one in enumerate(resume.experience)
        ),
        *(
            _Entry("Project", n, one.name, (one.name,), one.tools, one.bullets)
            for n, one in enumerate(resume.projects)
        ),
    ]
    fit = _compare(entries, resume.skills, title, description or "", company)
    points = [
        (point, item, entry.points[point.index])
        for item, entry in zip(fit.items, entries, strict=True)
        for point in item.points
        if entry.points[point.index].strip()
    ]
    # Of two that share as little, the one further down the page comes first.
    points.reverse()
    points.sort(key=lambda found: found[0].weight)
    where = "the role's title" if fit.basis == "title" else "the posting"
    out = []
    for point, item, text in points[:MAX_LEAVE_OUT]:
        text = " ".join(text[:MAX_LINE].split())
        quoted = text if len(text) <= _SHOWN else text[: _SHOWN - 1].rstrip() + "\u2026"
        shares = f"shares only {', '.join(point.matched)}" if point.matched else "shares no words"
        place = f"{item.section} {item.index + 1}, Bullet {point.index + 1}"
        out.append(f"{place}: \u201c{quoted}\u201d {shares} with {where}.")
    return out


def _compare(
    entries: Sequence[_Entry], skills: Iterable[str], title: str, description: str, company: str
) -> Fit:
    own = Vocabulary([*skills, *(tool for entry in entries for tool in entry.tools)])
    asked = own.read_posting(title, description, company)
    judge = _Judge(own, asked)
    return Fit(
        basis="description" if description.strip() else "title",
        asked=tuple((t.name, t in own.owned) for t in asked.terms if judge.is_skill(t)),
        items=tuple(judge.item(entry) for entry in entries),
    )


@dataclass(slots=True)
class _Shared:
    """What some of the user's text has in common with the posting."""

    skills: set[Term]
    others: set[Term]
    words: set[str]


class _Judge:
    def __init__(self, own: Vocabulary, asked: Reading) -> None:
        self._own = own
        self._asked = asked

    def is_skill(self, term: Term) -> bool:
        """Whatever the user lists as a skill is one."""
        return term.skill or term in self._own.owned

    def item(self, entry: _Entry) -> ItemFit:
        heads = [self._shared(self._own.read(line)) for line in entry.lines]
        if entry.tools:
            terms = {term for tool in entry.tools for term in self._own.terms_of(tool)}
            heads.append(self._shared(Reading(dict.fromkeys(terms))))
        points = [self._shared(self._own.read(point)) for point in entry.points]
        both = [*heads, *points]
        whole = _Shared(
            set().union(*(one.skills for one in both)),
            set().union(*(one.others for one in both)),
            set().union(*(one.words for one in both)),
        )
        level = "none"
        if whole.skills or whole.others or whole.words:
            strong = len(whole.skills) >= 2 or any(_level(one) == "strong" for one in both)
            level = "strong" if strong else "some"
        return ItemFit(
            section=entry.section,
            index=entry.index,
            name=entry.name,
            level=level,
            matched=self._names(whole),
            points=tuple(
                PointFit(n, _level(one), self._names(one), _weight(one))
                for n, one in enumerate(points)
            ),
        )

    def _shared(self, reading: Reading) -> _Shared:
        terms = [term for term in reading.terms if term in self._asked.terms]
        # A skill in the user's own words, such as "Welding", is not counted again as a word.
        counted = {
            stem(word) for term in terms if not term.known for word in term.name.casefold().split()
        }
        return _Shared(
            {term for term in terms if self.is_skill(term)},
            {term for term in terms if not self.is_skill(term)},
            {word for word in reading.words if word in self._asked.words and word not in counted},
        )

    def _names(self, shared: _Shared) -> tuple[str, ...]:
        """Skills first, then other words, each as the posting has them and in its order."""
        terms = self._asked.terms
        names = [
            *(term.name for term in terms if term in shared.skills),
            *(term.name for term in terms if term in shared.others),
            *(word for key, word in self._asked.words.items() if key in shared.words),
        ]
        seen = {name.casefold(): name for name in reversed(names)}
        return tuple(name for name in names if seen.get(name.casefold()) == name)


def _weight(shared: _Shared) -> int:
    return 2 * len(shared.skills) + len(shared.others) + len(shared.words)


def _level(shared: _Shared) -> str:
    """Strong: two of the posting's skills, one skill and another word, or three other words."""
    skills, others = len(shared.skills), len(shared.others) + len(shared.words)
    if skills >= 2 or (skills and others) or others >= 3:
        return "strong"
    return "some" if skills or others else "none"
