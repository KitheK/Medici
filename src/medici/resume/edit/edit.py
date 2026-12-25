"""Turn the browser's edited resume into a document and a one-page PDF.

Edited text is untrusted: the renderer escapes every value, and nothing here adds text to LaTeX
without escaping it. Errors say where a problem is and never repeat the resume's text.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Any

from medici.resume.compile import CompileError, PageLimitError, compile_pdf
from medici.resume.edit.text import clean, places, unprintable
from medici.resume.render import escape_latex, render_resume
from medici.resume.render.render import email_tex, link_tex, shown_link
from medici.resume.schema.facts import (
    ContactFact,
    EducationEntry,
    ExperienceEntry,
    ProjectEntry,
    ResumeDocument,
    ToolGroups,
)

_MAX_CHARS = 100_000
_MAX_PIECES = 2_000


# --- from the browser --------------------------------------------------------


def document_from_edits(data: Mapping[str, Any]) -> ResumeDocument:
    """Read edited resume JSON, in the shape of `ResumeDocument.to_dict()`.

    Text is kept exactly as typed, and unfinished entries are allowed, so saving never loses work.
    Raises ValueError for a wrong shape, including a field that is not supported.
    """
    lists = {"education", "experience", "projects", "skills", "certificates", "spoken_languages"}
    root = _object(data, "the resume", lists)
    doc = ResumeDocument(
        education=tuple(
            EducationEntry(
                school=_text(entry, "school", here),
                degree=_text(entry, "degree", here),
                dates=_text(entry, "dates", here),
                location=_text(entry, "location", here) or None,
                awards=_texts(entry.get("awards"), f"{here}, awards", f"{here}, award"),
                courses=_texts(entry.get("courses"), f"{here}, courses", f"{here}, course"),
            )
            for here, entry in _entries(
                root,
                "education",
                "Education",
                {"school", "degree", "dates", "location", "awards", "courses"},
            )
        ),
        experience=tuple(
            ExperienceEntry(
                employer=_text(entry, "employer", here),
                title=_text(entry, "title", here),
                dates=_text(entry, "dates", here),
                location=_text(entry, "location", here) or None,
                bullets=_texts(entry.get("bullets"), f"{here}, bullets", f"{here}, bullet"),
            )
            for here, entry in _entries(
                root,
                "experience",
                "Experience",
                {"employer", "title", "dates", "location", "bullets"},
            )
        ),
        projects=tuple(
            ProjectEntry(
                name=_text(entry, "name", here),
                dates=_text(entry, "dates", here),
                tools=_texts(entry.get("tools"), f"{here}, tools", f"{here}, tool"),
                bullets=_texts(entry.get("bullets"), f"{here}, bullets", f"{here}, bullet"),
                link=_text(entry, "link", here) or None,
            )
            for here, entry in _entries(
                {"projects": [], **root},
                "projects",
                "Project",
                {"name", "dates", "tools", "bullets", "link"},
            )
        ),
        skills=_texts(root.get("skills", ""), "skills", "Skill"),
        certificates=_texts(root.get("certificates"), "certificates", "Certificate"),
        spoken_languages=_texts(
            root.get("spoken_languages"), "spoken languages", "Spoken language"
        ),
    )
    sizes = [len(text) for _, text in places(doc)]
    if sum(sizes) > _MAX_CHARS:
        raise ValueError("the resume is too long")
    if len(sizes) > _MAX_PIECES:
        raise ValueError("the resume has too many entries")
    return doc


def _object(value: Any, here: str, fields: set[str]) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{here} must be an object")
    if not set(value) <= fields:
        raise ValueError(f"{here} has a field that is not supported")
    return value


def _entries(
    root: Mapping[str, Any], key: str, title: str, fields: set[str]
) -> Iterable[tuple[str, Mapping[str, Any]]]:
    rows = root.get(key)
    if not isinstance(rows, list):
        raise ValueError(f"{key} must be a list")
    for n, row in enumerate(rows, 1):
        yield f"{title} {n}", _object(row, f"{title} {n}", fields)


def _text(entry: Mapping[str, Any], key: str, here: str) -> str:
    value = entry.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(f"{here}, {key} must be text")
    return value


def _texts(value: Any, here: str, item: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise ValueError(f"{here} must be a list")
    for n, text in enumerate(value, 1):
        if not isinstance(text, str):
            raise ValueError(f"{item} {n} must be text")
    return tuple(value)


# --- to a PDF ----------------------------------------------------------------


def edited_pdf(
    doc: ResumeDocument,
    contact: ContactFact | None = None,
    groups: ToolGroups | None = None,
) -> bytes:
    """Return the one-page PDF, or raise `CompileError` with a message fit to show the user.

    `contact` is the user's own name and details from their facts, for the heading,
    and `groups` their own groups of tools, for the skills.
    `PageLimitError` means it is longer than one page. Text is never cut or shrunk to fit.
    """
    tex = render_resume(_tidy(doc), contact=contact, groups=groups)
    lines = _wide_lines(doc) + _wide_contact(contact)
    problem = _try(_refuse_wide_lines(tex, lines))
    if isinstance(problem, bytes):
        return problem
    if isinstance(problem, PageLimitError):
        raise PageLimitError(
            "The resume is longer than one page. Shorten or remove something: nothing was cut."
        )
    bad = [place for place, text in places(doc) if unprintable(text)]
    if bad:
        raise CompileError(f"{bad[0]} has a character that cannot be printed in the PDF.")
    # If it compiles without the width checks, a width check is what stopped it.
    if lines and isinstance(_try(tex), (bytes, PageLimitError)):
        longest = max(lines, key=lambda line: line[1])[0]
        raise CompileError(
            "A line is too wide for the page and would be cut off. "
            f"The longest is in {longest}. Shorten it."
        )
    raise problem


def _try(tex: str) -> bytes | CompileError:
    try:
        return compile_pdf(tex)
    except CompileError as error:
        return error


def _tidy(doc: ResumeDocument) -> ResumeDocument:
    """Clean every value for one line of LaTeX, and leave out what is blank."""

    def lines(values: Iterable[str]) -> tuple[str, ...]:
        return tuple(text for text in map(clean, values) if text)

    education = (
        EducationEntry(
            clean(e.school),
            clean(e.degree),
            clean(e.dates),
            clean(e.location or ""),
            lines(e.awards),
            lines(e.courses),
        )
        for e in doc.education
    )
    experience = (
        ExperienceEntry(
            clean(e.employer),
            clean(e.title),
            clean(e.dates),
            clean(e.location or ""),
            lines(e.bullets),
        )
        for e in doc.experience
    )
    projects = (
        ProjectEntry(
            clean(p.name),
            clean(p.dates),
            lines(p.tools),
            lines(p.bullets),
            clean(p.link or "") or None,
        )
        for p in doc.projects
    )
    return replace(
        doc,
        education=tuple(
            e
            for e in education
            if e.school or e.degree or e.dates or e.location or e.awards or e.courses
        ),
        experience=tuple(
            e for e in experience if e.employer or e.title or e.dates or e.location or e.bullets
        ),
        projects=tuple(
            p for p in projects if p.name or p.dates or p.tools or p.bullets or p.link
        ),
        skills=lines(doc.skills),
        certificates=lines(doc.certificates),
        spoken_languages=lines(doc.spoken_languages),
    )


_BEGIN = r"\begin{document}"


# A heading row never wraps, and neither does a long unbroken word. TeX would let both run off the
# page without an error, so measure them first.
_ROW = r"0.97\textwidth"
_BODY = r"0.92\textwidth"
_LONG_WORD = 40
_WRAPS = re.compile(r", (?:bullet|award|course|link)\b|^(?:Skill|Certificate|Spoken)")


def _wide_lines(doc: ResumeDocument) -> list[tuple[str, int, str, str]]:
    """Lines worth measuring: where, length in characters, LaTeX, and the width allowed."""
    lines: list[tuple[str, int, str, str]] = []

    def row(place: str, left: str, right: str, style: str) -> None:
        left, right = clean(left), clean(right)
        if left or right:
            tex = style % (escape_latex(left), escape_latex(right))
            lines.append((place, len(left) + len(right), tex, _ROW))

    heading = r"\textbf{%s}\quad %s"
    subheading = r"\textit{\small %s}\quad\textit{\small %s}"
    for n, school in enumerate(doc.education, 1):
        row(f"Education {n}", school.school, school.location or "", heading)
        row(f"Education {n}", school.degree, school.dates, subheading)
    for n, job in enumerate(doc.experience, 1):
        row(f"Experience {n}", job.title, job.dates, heading)
        row(f"Experience {n}", job.employer, job.location or "", subheading)
    for n, project in enumerate(doc.projects, 1):
        name, dates = clean(project.name), clean(project.dates)
        tools = ", ".join(tool for tool in map(clean, project.tools) if tool)
        left = rf"{{\small\textbf{{{escape_latex(name)}}} $|$ \emph{{{escape_latex(tools)}}}}}"
        tex = rf"{left}\quad {escape_latex(dates)}"
        lines.append((f"Project {n}", len(name) + len(tools) + len(dates), tex, _ROW))
    for place, text in places(doc):
        if _WRAPS.search(place):
            text = shown_link(text) if place.endswith("link") else text
            for word in re.split(r"[\s-]+", clean(text)):  # TeX can break a line at a hyphen
                if len(word) >= _LONG_WORD:
                    lines.append((place, len(word), rf"\small {escape_latex(word)}", _BODY))
    return lines


def _wide_contact(contact: ContactFact | None) -> list[tuple[str, int, str, str]]:
    """The heading's addresses, which never wrap."""
    if contact is None or not contact.name:
        return []
    shown = [(shown_link(link), link_tex(link)) for link in contact.links]
    if contact.email:
        shown.append((contact.email, email_tex(contact.email)))
    return [
        ("your contact details", len(text), rf"\small {tex}", r"\textwidth")
        for text, tex in shown
        if len(text) >= _LONG_WORD
    ]


def _refuse_wide_lines(tex: str, lines: list[tuple[str, int, str, str]]) -> str:
    checks = "".join(
        f"\\sbox0{{{line}}}\\ifdim\\wd0>{limit}\\errmessage{{too wide}}\\fi\n"
        for _, _, line, limit in lines
    )
    return tex.replace(_BEGIN, f"{_BEGIN}\n{checks}", 1)
