"""E5-7: Jake's layout. Grouped skills, the title first, and links that open but cannot attack."""

from __future__ import annotations

import re
import shutil
import subprocess
import zlib
from dataclasses import replace

import pytest

from medici.resume.compile import CompileError
from medici.resume.compile.compiler import count_pages, find_engine
from medici.resume.edit import edited_pdf
from medici.resume.render import render_resume
from medici.resume.render.render import email_tex, link_tex
from medici.resume.schema.facts import (
    ContactFact,
    EducationEntry,
    ExperienceEntry,
    ProjectEntry,
    ResumeDocument,
    ToolGroups,
)

GROUPS = ToolGroups(("Python", "SQL"), ("Flask",), ("Git", "VS Code"))
EMPTY = ResumeDocument(education=(), experience=(), skills=())


def skill_lines(skills, groups, **more) -> list[tuple[str, str]]:
    tex = render_resume(replace(EMPTY, skills=skills, **more), groups=groups)
    return re.findall(r"\\textbf\{([^}]*)\}\{: ([^}]*)\}", tex.partition(r"\section{")[2])


# --- skills ------------------------------------------------------------------------------------


def test_skills_print_in_the_users_groups_and_none_is_lost():
    skills = ("pandas", "git", "sql", "Python", "FLASK", "vs  code")
    lines = skill_lines(skills, GROUPS, certificates=("First Aid",), spoken_languages=("Welsh",))
    assert lines == [
        ("Languages", "sql, Python"),
        ("Frameworks", "FLASK"),
        ("Developer Tools", "git, vs  code"),
        ("Other", "pandas"),
        ("Certificates", "First Aid"),
        ("Spoken languages", "Welsh"),
    ]


def test_an_empty_group_is_left_out():
    assert skill_lines(("Python",), GROUPS) == [("Languages", "Python")]
    assert skill_lines((), GROUPS) == []


@pytest.mark.parametrize("groups", [None, ToolGroups()])
def test_without_groups_there_is_one_line_as_before(groups):
    assert skill_lines(("Python", "Git"), groups) == [("Skills", "Python, Git")]


def test_a_tool_in_two_groups_prints_once():
    groups = ToolGroups(languages=("SQL",), tools=("sql",))
    assert skill_lines(("SQL",), groups) == [("Languages", "SQL")]


# --- links -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("link", "shown"),
    [
        ("https://www.example.test/in/wren-a/", "example.test/in/wren-a"),
        ("https://code.example.test/wren/a_b", r"code.example.test/wren/a\_b"),
        ("https://example.test:8443/cite?user=wren", "example.test:8443/cite?user=wren"),
        # Two hyphens stay two hyphens: LaTeX would print one dash.
        ("https://example.test/a--b", "example.test/a-{}-b"),
    ],
)
def test_a_plain_https_link_is_underlined_and_opens(link, shown):
    assert link_tex(link) == rf"\href{{{link}}}{{\underline{{{shown}}}}}"


HOSTILE = [
    r"https://example.test/}\input{evil}",
    "https://example.test/{x}",
    r"https://example.test/\write18{x}",
    "https://example.test/50%25",
    "https://example.test/#top",
    "https://example.test/~wren",
    "https://example.test/a&b",
    "https://example.test/$x$",
    "https://example.test/^^5cinput",
    "https://example.test/a\nb",
    "https://example.test/a\n\nb",
    "https://example.test/ok\n",
    "https://example.test/a b",
    "https://example.test/ré",
    "https://wren@evil.example.test/",
    "https://example.test\\@evil.example.test",
    "http://example.test/wren",
    "javascript:alert(1)",
    "file:///etc/passwd",
    "run:calc.exe",
    "https://localhost",
    "https://",
    "",
]


@pytest.mark.privacy
@pytest.mark.parametrize("link", HOSTILE)
def test_any_other_link_is_plain_escaped_text(link):
    tex = link_tex(link)
    assert r"\href" not in tex and r"\underline" not in tex and "\n" not in tex
    # What is left once every escape is taken out holds nothing that LaTeX acts on.
    rest = re.sub(r"\\text[a-z]+\{\}|\\[&%$#_{}]", "", tex)
    assert not set(rest) & set("\\{}%$#&~^_"), tex


@pytest.mark.parametrize(
    "email",
    [
        "a%b@example.test",
        "a}b@example.test",
        "a@example.test\n",
        "a@b",
        "a@example.test?cc=x",
        "ä@example.test",
    ],
)
def test_only_a_plain_email_opens(email):
    assert r"\href" not in email_tex(email)
    plain = "wren.t+jobs@example.test"
    assert email_tex(plain) == rf"\href{{mailto:{plain}}}{{\underline{{{plain}}}}}"


def test_the_contact_row_is_phone_email_links_then_city():
    contact = ContactFact(
        "Wren", "w@example.test", "555 0100 22", ("https://a.example.test",), "Ely"
    )
    tex = render_resume(EMPTY, contact=contact)
    row = next(line for line in tex.splitlines() if line.startswith("    \\small "))
    places = [row.index(text) for text in ("555 0100", "mailto:", "https://a.", "$|$ Ely")]
    assert places == sorted(places)


# --- a real page -------------------------------------------------------------------------------

try:
    find_engine()
    _HAS_TEX = True
except CompileError:
    _HAS_TEX = False


def real(test):
    skip = pytest.mark.skipif(not _HAS_TEX, reason="needs a real pdflatex; none on this machine")
    return pytest.mark.integration(skip(test))


BULLETS = (
    "Built a Flask and PostgreSQL service that stores 40,000 sensor readings a day for three labs",
    "Cut the nightly report from 25 minutes to 3 by moving slow queries into one indexed view",
    "Wrote 120 tests and a pipeline, so every change is checked before it ships",
)
LONG = "https://code.example.test/rowan/tidepool--viewer_2"
CONTACT = ContactFact(
    "Rowan Ellery-Marsh",
    "rowan@example.test",
    "+1 555 0142",
    ("https://www.example.test/in/rowan", "https://code.example.test/rowan"),
    "Guelph, ON",
)
STUDENT = ResumeDocument(
    education=(
        EducationEntry(
            "Fernhill College",
            "BSc in Computer Science",
            "Sep 2023 -- Expected Apr 2027",
            "Guelph, ON",
            ("Fernhill Entrance Award",),
            ("Data Structures", "Operating Systems", "Databases"),
        ),
    ),
    experience=tuple(
        ExperienceEntry(employer, title, dates, "Ficton, EX", BULLETS)
        for employer, title, dates in (
            ("Loominary Labs", "Software Developer Intern", "May 2026 -- Aug 2026"),
            ("Oakmoss Institute", "Research Assistant", "Sep 2025 -- Apr 2026"),
            ("Paperbyte Systems", "IT Support Assistant", "May 2025 -- Aug 2025"),
        )
    ),
    projects=(
        ProjectEntry(
            "Bus board", "2026", ("Python",), BULLETS[:2], "https://example.test/bus-board"
        ),
        ProjectEntry(
            "Tidepool",
            "Sep 2025 -- Dec 2025",
            ("TypeScript", "React", "PostgreSQL", "Docker", "GitHub Actions"),
            BULLETS[1:],
            LONG,
        ),
        ProjectEntry("Quill", "2024", ("C++",), (), "https://example.test/#quill"),
    ),
    skills=("Python", "SQL", "Flask", "Git", "pandas"),
    certificates=("Standard First Aid",),
    spoken_languages=("English", "French"),
)


def _links(pdf: bytes) -> list[str]:
    """Every address the PDF opens."""
    parts = [pdf]
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", pdf, re.S):
        try:
            parts.append(zlib.decompressobj().decompress(match.group(1)))
        except zlib.error:
            continue
    return [uri.decode() for uri in re.findall(rb"/URI\s*\((.*?)\)", b"\n".join(parts))]


@real
def test_a_full_student_resume_reads_in_order_and_its_links_open(tmp_path):
    pdf = edited_pdf(STUDENT, CONTACT, GROUPS)
    assert count_pages(pdf) == 1
    # The link with a "#" is only text.
    assert sorted(_links(pdf)) == sorted(
        ["mailto:rowan@example.test", *CONTACT.links, "https://example.test/bus-board", LONG]
    )
    tool = shutil.which("pdftotext")
    if tool is None:
        pytest.skip("needs pdftotext to read the page back")
    path = tmp_path / "resume.pdf"
    path.write_bytes(pdf)
    # -raw is the order of the text inside the file, which is what copying it gives.
    run = subprocess.run(
        [tool, "-raw", "-enc", "UTF-8", path, "-"], capture_output=True, check=True
    )
    lines = run.stdout.decode("utf-8").splitlines()
    expected = [
        "Rowan Ellery-Marsh",
        "+1 555 0142 | rowan@example.test | example.test/in/rowan | code.example.test/rowan"
        " | Guelph, ON",
        "Education",
        "Fernhill College Guelph, ON",
        "BSc in Computer Science Sep 2023 – Expected Apr 2027",
        "• Awards: Fernhill Entrance Award",
        "Experience",
        "Software Developer Intern May 2026 – Aug 2026",
        "Loominary Labs Ficton, EX",
        "Research Assistant Sep 2025 – Apr 2026",
        "Projects",
        "Bus board | Python | example.test/bus-board 2026",
        "Tidepool | TypeScript, React, PostgreSQL, Docker, GitHub Actions Sep 2025 – Dec 2025",
        "code.example.test/rowan/tidepool--viewer_2",
        "Quill | C++ | example.test/#quill 2024",
        "Technical Skills",
        "Languages: Python, SQL",
        "Frameworks: Flask",
        "Developer Tools: Git",
        "Other: pandas",
        "Certificates: Standard First Aid",
        "Spoken languages: English, French",
    ]
    assert [line for line in lines if line in expected] == expected
    job = lines.index("Loominary Labs Ficton, EX")
    assert lines[job + 1 : job + 4] == [f"• {text}" for text in BULLETS]


@real
def test_hostile_links_compile_as_text():
    # One that only ends in a line break is tidied first, and is then an ordinary link.
    links = [link for link in HOSTILE if not link.endswith("\n")]
    projects = tuple(ProjectEntry(f"P{n}", "2026", link=link) for n, link in enumerate(links))
    contact = ContactFact("Wren", "a%b@example.test", links=tuple(HOSTILE[:3]))
    for few in (projects[:12], projects[12:]):
        assert _links(edited_pdf(replace(STUDENT, experience=(), projects=few), contact)) == []


@real
def test_an_address_too_long_for_the_heading_is_an_error():
    contact = replace(CONTACT, links=("https://example.test/" + "x" * 130,))
    with pytest.raises(CompileError, match="too wide.*your contact details"):
        edited_pdf(STUDENT, contact)
