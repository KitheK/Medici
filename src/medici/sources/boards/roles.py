"""Decide from a title whether a job is a tech internship or co-op."""

from __future__ import annotations

import re


def _words(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"\b(?:{pattern})\b", re.IGNORECASE)


_STUDENT = _words(r"interns?|internships?|co-?ops?|stagiaires?|students?|étudiante?s?")
_STAGE = re.compile(r"^stage\b|\bstage en\b", re.IGNORECASE)  # French; not "early stage"
_SENIOR = _words(r"senior|sr|staff|principal|director|head|vp|vice president")
# People who run student programmes, not students.
_PROGRAMME_STAFF = re.compile(
    r"\brecruiters?\b"
    r"|\b(?:internships?|interns?|students?|campus|university|co-?op|early careers?|graduate)"
    r" (?:programs?|recruit\w*|talent|relations)\b.*\b(?:manager|lead|specialist|coordinator)\b"
    r"|\b(?:manager|lead|specialist|coordinator)\b.*\b(?:internships?|students?|campus|university"
    r"|co-?op|early careers?) (?:programs?|recruit\w*|talent|relations)\b",
    re.IGNORECASE,
)
_TECH = _words(
    r"software|logicielle?s?|developers?|développeu(?:r|se)s?|développement|programmers?"
    r"|programmeu(?:r|se)s?|engineer(?:s|ing)?|ingénieure?s?|ingénierie|technology|technical"
    r"|tech|data|données|analytics|machine learning|ml|ai|ia|deep learning|computer vision|nlp"
    r"|robotics|firmware|hardware|embedded|electrical|asic|fpga|silicon|verification|cloud"
    r"|devops|sre|infrastructure|platform|security|cyber ?security|qa|test(?:ing)?|automation"
    r"|front[ -]?end|back[ -]?end|full[ -]?stack|web|mobile|ios|android|it|systems?|network"
    r"|research(?:er)?|scientist|quant(?:itative)?|algorithms?|product manag(?:er|ement)|product"
    r"|ux|ui"
)


def is_tech_internship(title: str, *, team: str = "", job_type: str = "") -> bool:
    """True for internships and co-ops in tech. New-grad and junior roles are not internships.

    `job_type` is the board's own field, such as Ashby's `Intern`. `team` only helps when the title
    does not name the work, as in "Summer 2027 Internship".
    """
    student = _STUDENT.search(title) or _STAGE.search(title) or _STUDENT.search(job_type)
    if not student or _SENIOR.search(title) or _PROGRAMME_STAFF.search(title):
        return False
    return bool(_TECH.search(title) or _TECH.search(team))
