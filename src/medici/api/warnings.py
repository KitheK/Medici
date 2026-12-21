"""Tie each warning from `check_edits` to the resume item it concerns."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import Any

from medici.api.schemas import RESUME_FIELDS
from medici.resume.schema.facts import UserFacts

UNFINISHED = "Fill in the empty fields to include this in the PDF."


def without_blanks(content: Mapping[str, Any]) -> dict[str, Any]:
    """Drop empty bullets, tools and skills, which are only half-typed rows."""

    def keep(values: list[str]) -> list[str]:
        return [value.strip() for value in values if value.strip()]

    out: dict[str, Any] = {"skills": keep(content.get("skills", []))}
    for section in RESUME_FIELDS:
        out[section] = [
            {key: keep(value) if isinstance(value, list) else value for key, value in entry.items()}
            for entry in content.get(section, [])
        ]
    return out


def resume_warnings(
    resume: Any, content: Mapping[str, Any], facts: UserFacts | None
) -> list[dict[str, Any]]:
    """Check one item at a time: the checker returns plain sentences that do not say where."""
    out: list[dict[str, Any]] = []

    def check(section: str, entry: Any) -> Counter[str]:
        document: dict[str, Any] = {"education": [], "experience": [], "projects": [], "skills": []}
        document[section] = [entry]
        doc = resume.document_from_edits(without_blanks(document))
        return Counter(resume.check_edits(doc, facts) if facts else [])

    def add(section: str, index: int, bullet: int | None, messages: Counter[str]) -> None:
        for message in messages:
            out.append({"section": section, "index": index, "bullet": bullet, "message": message})

    # Whatever the checker says about an empty resume is not about any one item.
    empty = resume.document_from_edits({"education": [], "experience": [], "skills": []})
    about_nothing = Counter(resume.check_edits(empty, facts) if facts else [])

    for section in RESUME_FIELDS:
        for index, entry in enumerate(content.get(section, [])):
            bare = {key: value for key, value in entry.items() if key != "bullets"}
            try:
                general = check(section, bare)
            except ValueError:
                add(section, index, None, Counter([UNFINISHED]))
                continue
            add(section, index, None, general - about_nothing)
            for number, bullet in enumerate(entry.get("bullets", [])):
                if bullet.strip():
                    found = check(section, {**bare, "bullets": [bullet]})
                    add(section, index, number, found - general)
    for index, skill in enumerate(content.get("skills", [])):
        if skill.strip():
            add("skills", index, None, check("skills", skill) - about_nothing)
    return out
