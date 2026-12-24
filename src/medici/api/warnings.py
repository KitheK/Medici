"""Tie each warning from `check_edits` to the resume item it concerns.

`check_edits` starts each warning with its place, such as "Experience 2, bullet 1: ...". The place
becomes the item's section and position, and the rest is shown beside that item.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from medici.resume.schema.facts import UserFacts

_SECTIONS = {
    "Education": "education",
    "Experience": "experience",
    "Project": "projects",
    "Skill": "skills",
    "Certificate": "certificates",
    "Spoken language": "spoken_languages",
}
_PLACE = re.compile(
    r"(?P<section>Education|Experience|Project|Skill|Certificate|Spoken language) (?P<index>\d+)"
    r"(?:, bullet (?P<bullet>\d+))?(?::\s*|,\s*)(?P<rest>.+)",
    re.DOTALL,
)


def placed(message: str) -> dict[str, Any]:
    """One warning as {section, index, bullet, message}; a warning with no place has None."""
    match = _PLACE.fullmatch(message.strip())
    if match is None:
        return {"section": None, "index": None, "bullet": None, "message": message}
    bullet = match["bullet"]
    return {
        "section": _SECTIONS[match["section"]],
        "index": int(match["index"]) - 1,
        "bullet": None if bullet is None else int(bullet) - 1,
        "message": match["rest"],
    }


def resume_warnings(
    resume: Any, content: Mapping[str, Any], facts: UserFacts | None
) -> list[dict[str, Any]]:
    """Warnings never block saving: an unreadable draft gives one warning instead."""
    if facts is None:
        message = "Add your own facts, so this resume can be checked against them."
        return [{"section": None, "index": None, "bullet": None, "message": message}]
    try:
        doc = resume.document_from_edits(dict(content))
    except ValueError as error:
        return [{"section": None, "index": None, "bullet": None, "message": str(error)}]
    return [placed(message) for message in resume.check_edits(doc, facts)]
