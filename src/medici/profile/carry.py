"""Keep what the first facts form does not know about when that form saves.

The form sends whole lists with no marks to say which item is which, so each new item is matched to
the saved one it most likely was: the same name first, then a new name with every other detail
unchanged. Any other item is new and gets nothing from an old one: an award must never move to a
school the user did not enter it for.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from difflib import SequenceMatcher
from typing import Any, TypeVar

from medici.resume.schema.facts import ContactFact, ToolGroups, UserFacts

T = TypeVar("T")
_SCHOOL = ("degree", "location", "start", "end")
_JOB = ("title", "location", "start", "end", "bullets")
_PROJECT = ("start", "end", "tools", "bullets")


def carry_over(new: UserFacts, saved: UserFacts) -> UserFacts:
    """`new`, with each field the first form lacks taken from `saved` where `new` has none."""
    return replace(
        new,
        schools=_carried(new.schools, saved.schools, _SCHOOL, ("expected", "awards", "courses")),
        employers=tuple(
            # A job the form gives an end date is over.
            replace(job, current=False) if job.end else job
            for job in _carried(new.employers, saved.employers, _JOB, ("kind", "current"))
        ),
        projects=_carried(new.projects, saved.projects, _PROJECT, ("link",)),
        contact=_contact(new.contact, saved.contact),
        tool_groups=_groups(new, saved),
        certificates=new.certificates or saved.certificates,
        spoken_languages=new.spoken_languages or saved.spoken_languages,
    )


def _carried(
    new: Sequence[T], saved: Sequence[T], known: Sequence[str], added: Sequence[str]
) -> tuple[T, ...]:
    scores = [
        (score, -i, -j)
        for i, item in enumerate(new)
        for j, old in enumerate(saved)
        if (score := _likeness(item, old, known))
    ]
    match: dict[int, int] = {}
    for _, i, j in sorted(scores, reverse=True):
        if -i not in match and -j not in match.values():
            match[-i] = -j
    out = []
    for i, item in enumerate(new):
        if i in match:
            old = saved[match[i]]
            values = {key: getattr(item, key) or getattr(old, key) for key in added}
            item = replace(item, **values)
        out.append(item)
    return tuple(out)


def _likeness(item: Any, old: Any, known: Sequence[str]) -> int:
    """How likely `item` is `old` after an edit; 0 when it is another item."""
    same = sum(bool(getattr(old, k)) and getattr(item, k) == getattr(old, k) for k in known)
    a, b = item.name.casefold(), old.name.casefold()
    if a == b:
        return 100 + same
    if any(getattr(item, k) != getattr(old, k) for k in known):
        return 0
    return 1 + same if same > 1 or SequenceMatcher(None, a, b).ratio() >= 0.8 else 0


def _contact(new: ContactFact | None, saved: ContactFact | None) -> ContactFact | None:
    if saved is None or not saved.city:
        return new
    if new is None:
        return ContactFact(name="", city=saved.city)
    return replace(new, city=new.city or saved.city)


def _groups(new: UserFacts, saved: UserFacts) -> ToolGroups:
    if new.tool_groups != ToolGroups():
        return new.tool_groups
    groups = {
        name: tuple(tool for tool in getattr(saved.tool_groups, name) if tool in new.tools)
        for name in ("languages", "frameworks", "tools")
    }
    return ToolGroups(**groups)
