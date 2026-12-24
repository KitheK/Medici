"""compile_pdf with the real pdflatex. Skipped where TeX is not installed (CI has none)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from medici.resume.compile import compiler
from medici.resume.compile.compiler import CompileError, compile_pdf
from medici.resume.render.render import render_resume
from medici.resume.schema.facts import (
    EducationEntry,
    ExperienceEntry,
    ProjectEntry,
    ResumeDocument,
)

try:
    _ENGINE = compiler.find_engine()
except CompileError:
    _ENGINE = None

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(_ENGINE is None, reason="needs a real pdflatex; none on this machine"),
]

# Invented employers, schools and projects only.
_EMPLOYERS = (
    "Loominary Labs", "Paperbyte Systems", "Widgetry & Sons", "Hexabyte Analytics",
    "Cloudfable Inc", "Nimbus #9", "Riverglass LLC", "Tessera_Works", "Café Exemplaire",
    "Substrate 100%",
)
_BULLETS = (
    "Cut a nightly batch from 4 hours to 20 minutes by caching fixture payloads.",
    r"Handled awkward input: 50% & $5 #1 a_b {c} ~d ^e \input{evil} \write18{echo no}.",
    "Moved twelve services to example.test without downtime; wrote the runbook the team still uses "
    "and trained four colleagues on it over two months.",
    "Led a naïve-looking rewrite — it’s now the “reference” build.",
)
_TOOLS = ("Python", "C++", "C#", ".NET", "PostgreSQL", "Terraform", "Go", "Linux")


def _resume(n: int, *, jobs: int, bullets: int, projects: int) -> ResumeDocument:
    return ResumeDocument(
        education=tuple(
            EducationEntry(
                school=f"{place} Example Institute",
                degree="B.S. Computer Science",
                location="Sampleville, EX" if n % 2 else None,
                dates="Sep 2015 -- May 2019",
            )
            for place in ("North", "South")[: 1 + n % 2]
        ),
        experience=tuple(
            ExperienceEntry(
                employer=_EMPLOYERS[(n + j) % len(_EMPLOYERS)],
                title="Platform Engineer",
                location="Ficton, EX" if j % 2 else None,
                dates=f"Jun {2019 - j} -- May {2020 - j}",
                bullets=tuple(_BULLETS[(n + b) % len(_BULLETS)] for b in range(bullets)),
            )
            for j in range(jobs)
        ),
        projects=tuple(
            ProjectEntry(
                name=f"fixture_cache-{p}",
                dates="Jan 2018 -- Apr 2018",
                tools=_TOOLS[p : p + 3],
                bullets=_BULLETS[:1],
            )
            for p in range(projects)
        ),
        skills=_TOOLS[: n % (len(_TOOLS) + 1)],
    )


_TWENTY = [
    _resume(n, jobs=1 + n % 3, bullets=1 + n % 4, projects=n % 3) for n in range(20)
]


@pytest.mark.parametrize("resume", _TWENTY, ids=[f"resume{n}" for n in range(20)])
def test_twenty_synthetic_resumes_are_one_page(resume):
    pdf = compile_pdf(render_resume(resume))
    assert pdf.startswith(b"%PDF-")
    assert compiler.count_pages(pdf) == 1


def test_a_resume_that_overflows_is_an_error():
    long = _resume(0, jobs=12, bullets=4, projects=3)
    with pytest.raises(CompileError, match="more than one page"):
        compile_pdf(render_resume(long))


def _doc(body: str, preamble: str = "") -> str:
    return (
        "\\documentclass{article}" + preamble + "\\begin{document}x" + body + "\\end{document}\n"
    )


def test_input_cannot_read_outside_the_folder(tmp_path):
    (tmp_path / "outside.tex").write_text("outside", encoding="utf-8")
    with pytest.raises(CompileError, match="could not be compiled"):
        compile_pdf(_doc(f"\\input{{{(tmp_path / 'outside.tex').as_posix()}}}"))


def test_cannot_write_outside_the_folder(tmp_path):
    target = tmp_path / "written.txt"
    body = f"\\newwrite\\f\\immediate\\openout\\f={target.as_posix()} \\immediate\\write\\f{{x}}"
    with pytest.raises(CompileError, match="could not be compiled"):
        compile_pdf(_doc(body))
    assert not target.exists()


def test_shell_commands_are_off():
    # \pdfshellescape is 0 only when every \write18 is disabled (2 would mean "restricted").
    assert compile_pdf(_doc("\\ifnum\\pdfshellescape=0 \\else\\undefinedcommand\\fi"))


def test_a_missing_package_fails_instead_of_being_downloaded():
    with pytest.raises(CompileError, match="could not be compiled"):
        compile_pdf(_doc("", "\\usepackage{medicinosuchpackage}"))


def test_an_endless_document_hits_the_time_limit():
    with pytest.raises(CompileError, match="time limit"):
        compile_pdf(_doc("\\def\\x{\\x}\\x"), timeout_s=8)


def test_heading_empty_sections_and_angle_brackets_compile():
    """E5-6: a heading from the user's facts, no empty sections, and < > | in the text."""
    from medici.resume.schema import ContactFact

    doc = ResumeDocument(
        education=(),
        experience=(
            ExperienceEntry(
                employer="Loominary <Labs>",
                title="Dev | QA",
                dates="2025",
                bullets=("Checked that a < b > c before each release.",),
            ),
        ),
        skills=("Python",),
    )
    contact = ContactFact(
        name="Wren Talbot-Ashe",
        email="wren@example.test",
        phone="+1 555 0100",
        links=("https://example.test/wren",),
    )
    pdf = compile_pdf(render_resume(doc, contact=contact))
    assert pdf.startswith(b"%PDF")


def test_the_profile_fields_compile_on_one_page():
    doc = _resume(1, jobs=1, bullets=1, projects=1)
    school = replace(
        doc.education[0], awards=("Dean's List & Medal 100%",), courses=("Compilers", "C# {x}")
    )
    project = replace(doc.projects[0], link="https://code.example.test/a_b~c#d")
    full = replace(
        doc,
        education=(school,),
        projects=(project,),
        certificates=("Quillmark Cloud #1",),
        spoken_languages=("English", "Français"),
    )
    assert compile_pdf(render_resume(full)).startswith(b"%PDF")
    only = ResumeDocument(education=(), experience=(), skills=(), spoken_languages=("Welsh",))
    assert compile_pdf(render_resume(only)).startswith(b"%PDF")
