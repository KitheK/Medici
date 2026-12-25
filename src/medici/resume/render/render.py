"""Render validated resume JSON into Jake's LaTeX template."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from pathlib import Path

from medici.resume.render.escape import escape_latex
from medici.resume.schema.facts import ContactFact, ResumeDocument, ToolGroups

TEMPLATE_MACROS: tuple[str, ...] = (
    "@@MEDICI_HEADING@@",
    "@@MEDICI_EDUCATION@@",
    "@@MEDICI_EXPERIENCE@@",
    "@@MEDICI_PROJECTS@@",
    "@@MEDICI_SKILLS@@",
)

_DEFAULT_TEMPLATE = Path(__file__).resolve().parents[4] / "templates" / "jakes.tex"


def _repo_template_path() -> Path:
    return _DEFAULT_TEMPLATE


def load_template(path: Path | None = None) -> str:
    template_path = path or _repo_template_path()
    return template_path.read_text(encoding="utf-8")


def _heading_block(contact: ContactFact | None) -> str:
    """The user's name and how to reach them, only from their own facts; nothing when absent.

    In Jake's order: phone, email, links. The city comes last.
    """
    if contact is None or not contact.name:
        return ""
    reach = [
        escape_latex(contact.phone or ""),
        email_tex(contact.email or ""),
        *map(link_tex, contact.links),
        escape_latex(contact.city or ""),
    ]
    lines = [
        r"\begin{center}",
        f"    \\textbf{{\\Huge \\scshape {escape_latex(contact.name)}}} \\\\ \\vspace{{1pt}}",
    ]
    parts = [part for part in reach if part]
    if parts:
        lines.append("    \\small " + " $|$ ".join(parts))
    lines.append(r"\end{center}")
    return "\n".join(lines) + "\n"


def shown_link(link: str) -> str:
    """A link as it reads on paper: no scheme, no "www.", no trailing slash."""
    text = link.split("://", 1)[-1]
    text = text[4:] if text.startswith("www.") else text
    return text.rstrip("/")


# The only addresses that become clickable. None of these characters means anything to LaTeX here
# but "_", which `\href` takes as it is. Anything else (\ { } % # ~ & $ ^, spaces, letters beyond
# ASCII, other schemes) is printed as plain escaped text.
_SAFE_LINK = re.compile(
    r"https://[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?::[0-9]{1,5})?(?:/[A-Za-z0-9._/?=@+-]*)?"
)
_SAFE_EMAIL = re.compile(r"[A-Za-z0-9._+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")


def link_tex(link: str) -> str:
    """The link as LaTeX: underlined and clickable if it is plainly safe, else only its text."""
    return _address_tex(link, link, shown_link(link), _SAFE_LINK)


def email_tex(email: str) -> str:
    """The email as LaTeX, under the same rule as `link_tex`."""
    return _address_tex(f"mailto:{email}", email, email, _SAFE_EMAIL)


def _address_tex(target: str, address: str, shown: str, safe: re.Pattern[str]) -> str:
    # Two hyphens would print as one dash, which is another address.
    text = re.sub("-(?=-)", "-{}", escape_latex(" ".join(shown.split())))
    return f"\\href{{{target}}}{{\\underline{{{text}}}}}" if safe.fullmatch(address) else text


def _section(title: str, body: list[str]) -> str:
    return (
        "\n".join(
            [
                f"\\section{{{title}}}",
                r" \resumeSubHeadingListStart",
                *body,
                r" \resumeSubHeadingListEnd",
            ]
        )
        + "\n"
    )


def _items(texts: Iterable[str]) -> list[str]:
    """A bulleted list, or nothing: LaTeX refuses an empty list."""
    items = [f" \\resumeItem{{{escape_latex(text)}}}" for text in texts]
    return [r" \resumeItemListStart", *items, r" \resumeItemListEnd"] if items else []


def _education_block(doc: ResumeDocument) -> str:
    """Left out entirely when there is no education: LaTeX refuses an empty list."""
    if not doc.education:
        return ""
    lines: list[str] = []
    for entry in doc.education:
        school = escape_latex(entry.school)
        degree = escape_latex(entry.degree)
        dates = escape_latex(entry.dates)
        location = escape_latex(entry.location or "")
        lines.append(" \\resumeSubheading")
        lines.append(f" {{{school}}}{{{location}}}")
        lines.append(f" {{{degree}}}{{{dates}}}")
        extra = [("Awards", entry.awards), ("Relevant courses", entry.courses)]
        lines += _items([f"{title}: {', '.join(texts)}" for title, texts in extra if texts])
    return "%-----------EDUCATION-----------\n" + _section("Education", lines)


def _experience_block(doc: ResumeDocument) -> str:
    """Title first, then the employer, as in Jake's. Left out when there is no experience."""
    if not doc.experience:
        return ""
    lines: list[str] = []
    for entry in doc.experience:
        title = escape_latex(entry.title)
        employer = escape_latex(entry.employer)
        dates = escape_latex(entry.dates)
        location = escape_latex(entry.location or "")
        lines.append(" \\resumeSubheading")
        lines.append(f" {{{title}}}{{{dates}}}")
        lines.append(f" {{{employer}}}{{{location}}}")
        lines += _items(entry.bullets)
    return "%-----------EXPERIENCE-----------\n" + _section("Experience", lines)


def _projects_block(doc: ResumeDocument) -> str:
    if not doc.projects:
        return ""
    lines = [
        "%-----------PROJECTS-----------",
        r"\section{Projects}",
        r" \resumeSubHeadingListStart",
    ]
    for entry in doc.projects:
        name = escape_latex(entry.name)
        dates = escape_latex(entry.dates)
        tools = ", ".join(escape_latex(t) for t in entry.tools)
        heading = f"\\textbf{{{name}}}"
        if tools:
            heading += f" $|$ \\emph{{{tools}}}"
        if entry.link:
            # The template puts the link on its own line when it does not fit beside the rest.
            lines.append(" \\resumeLinkedProjectHeading")
            lines.append(f" {{{heading}}}{{{dates}}}{{{link_tex(entry.link)}}}")
        else:
            lines.append(" \\resumeProjectHeading")
            lines.append(f" {{{heading}}}{{{dates}}}")
        lines += _items(entry.bullets)
    lines.append(r" \resumeSubHeadingListEnd")
    return "\n".join(lines) + "\n"


def _grouped(
    skills: Iterable[str], groups: ToolGroups | None
) -> list[tuple[str, tuple[str, ...]]]:
    """The skills in the user's own groups, in Jake's order. One in no group goes to "Other"."""
    if groups is None or groups == ToolGroups():
        return [("Skills", tuple(skills))]
    named = (
        ("Languages", groups.languages),
        ("Frameworks", groups.frameworks),
        ("Developer Tools", groups.tools),
    )
    titles: dict[str, str] = {}
    for title, tools in named:
        for tool in tools:
            titles.setdefault(_same(tool), title)
    placed: dict[str, list[str]] = {title: [] for title, _ in named} | {"Other": []}
    for skill in skills:
        placed[titles.get(_same(skill), "Other")].append(skill)
    return [(title, tuple(texts)) for title, texts in placed.items()]


def _same(text: str) -> str:
    """Equal for two spellings that differ only in case, spaces or how accents are stored."""
    return " ".join(unicodedata.normalize("NFC", text).split()).casefold()


def _skills_block(doc: ResumeDocument, tool_groups: ToolGroups | None) -> str:
    """Left out entirely when there are no skills, certificates or spoken languages."""
    groups = [
        *_grouped(doc.skills, tool_groups),
        ("Certificates", doc.certificates),
        ("Spoken languages", doc.spoken_languages),
    ]
    lines = [
        f" \\textbf{{{title}}}{{: {', '.join(map(escape_latex, texts))}}}"
        for title, texts in groups
        if texts
    ]
    if not lines:
        return ""
    title = "Technical Skills" if doc.skills else "Skills"
    return (
        "%-----------PROGRAMMING SKILLS-----------\n"
        f"\\section{{{title}}}"
        "\n"
        r" \begin{itemize}[leftmargin=0.15in, label={}]"
        "\n"
        r" \small{\item{"
        "\n"
        + " \\\\\n".join(lines)
        + "\n"
        " }}\n"
        r" \end{itemize}"
        "\n"
    )


def _fill_template_macros(template: str, replacements: dict[str, str]) -> str:
    """Substitute each macro once on the template text only (not on replacement bodies)."""
    for macro in TEMPLATE_MACROS:
        if macro not in template:
            msg = f"missing template macro {macro!r}"
            raise ValueError(msg)
    pattern = re.compile("|".join(re.escape(m) for m in TEMPLATE_MACROS))

    def _replace(match: re.Match[str]) -> str:
        key = match.group(0)
        return replacements[key]

    return pattern.sub(_replace, template)


def render_resume(
    resume: ResumeDocument | Mapping[str, object],
    *,
    template_path: Path | None = None,
    contact: ContactFact | None = None,
    groups: ToolGroups | None = None,
) -> str:
    """Return a complete `.tex` document from resume JSON and Jake's template.

    `contact` and `groups` are the user's own, from their facts: the resume JSON never carries a
    name, and its skills are one flat list. Without groups they print as one line.
    """
    document = resume if isinstance(resume, ResumeDocument) else ResumeDocument.from_dict(resume)
    template = load_template(template_path)
    replacements = {
        TEMPLATE_MACROS[0]: _heading_block(contact),
        TEMPLATE_MACROS[1]: _education_block(document),
        TEMPLATE_MACROS[2]: _experience_block(document),
        TEMPLATE_MACROS[3]: _projects_block(document),
        TEMPLATE_MACROS[4]: _skills_block(document, groups),
    }
    return _fill_template_macros(template, replacements)
