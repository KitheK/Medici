"""edited_pdf: hostile and unfinished edits, and clear errors instead of cut text."""

from __future__ import annotations

import re
import shutil
import subprocess

import pytest

from medici.resume.compile import CompileError, PageLimitError
from medici.resume.compile.compiler import count_pages, find_engine
from medici.resume.edit import document_from_edits, edit, edited_pdf
from medici.resume.prompt.generate import facts_to_resume_document
from medici.resume.schema.facts import (
    EducationEntry,
    ExperienceEntry,
    ProjectEntry,
    ResumeDocument,
)
from tests.resume.sample_fact_sets import SAMPLE_FACT_SETS

_SCHOOL = EducationEntry(school="North Example Institute", degree="B.S. CS", dates="2015 -- 2019")
_JOB = ExperienceEntry(employer="Loominary Labs", title="Engineer", dates="2019", bullets=("Ok.",))


def _doc(**parts) -> ResumeDocument:
    base = {"education": (_SCHOOL,), "experience": (_JOB,), "skills": ("Python",)}
    return ResumeDocument(**{**base, **parts})


def _bullets(*texts: str) -> ResumeDocument:
    job = ExperienceEntry(employer="Loominary Labs", title="Engineer", dates="2019", bullets=texts)
    return _doc(experience=(job,))


# --- without TeX -------------------------------------------------------------


@pytest.fixture
def sent(monkeypatch):
    """Collect the LaTeX that would be compiled."""
    sources: list[str] = []

    def fake(tex: str) -> bytes:
        sources.append(tex)
        return b"%PDF-"

    monkeypatch.setattr(edit, "compile_pdf", fake)
    return sources


def test_empty_sections_are_left_out(sent):
    edited_pdf(_doc(education=(), experience=()))
    assert r"\section{Education}" not in sent[0]
    assert r"\section{Experience}" not in sent[0]
    assert r"\section{Technical Skills}" in sent[0]


def test_blank_lines_and_entries_are_left_out(sent):
    blank = ExperienceEntry(employer="", title=" ", dates="", bullets=("",))
    edited_pdf(_doc(experience=(_JOB, blank), skills=("Python", " ", "Go")))
    assert sent[0].count(r"\item\small") == 1  # only the macro's own definition
    assert sent[0].count("\\resumeSubheading\n") == 2
    assert "{: Python, Go}" in sent[0]


def test_line_breaks_and_invisible_characters_cannot_break_the_layout(sent):
    edited_pdf(_bullets("one\n\n\ttwo\x00\u200b\u2028three e\u0301"))
    assert r"\resumeItem{one two three é}" in sent[0]


def test_every_typed_value_reaches_latex_escaped(sent):
    bad = r"\input{x}%$&#^^5c\end{document}\write18{y}"
    edited_pdf(
        _doc(
            education=(EducationEntry(school=bad, degree=bad, dates=bad, location=bad),),
            experience=(
                ExperienceEntry(employer=bad, title=bad, dates=bad, location=bad, bullets=(bad,)),
            ),
            projects=(ProjectEntry(name=bad, dates=bad, tools=(bad,), bullets=(bad,)),),
            skills=(bad, "x" * 50 + bad),
        )
    )
    assert not re.search(r"\\(input\{x|write)", sent[0])
    assert "^^" not in sent[0]
    assert sent[0].count(r"\end{document}") == 1
    assert sent[0].count(r"\begin{document}") == 1


def test_too_long_is_explained(monkeypatch):
    def fake(tex):
        raise PageLimitError("x")

    monkeypatch.setattr(edit, "compile_pdf", fake)
    with pytest.raises(PageLimitError, match="longer than one page.*[Nn]othing was cut"):
        edited_pdf(_doc())


@pytest.mark.privacy
def test_unprintable_text_is_located_not_repeated(monkeypatch):
    def fake(tex):
        raise CompileError("x")

    monkeypatch.setattr(edit, "compile_pdf", fake)
    with pytest.raises(CompileError) as caught:
        edited_pdf(_bullets("Fine", "Quillon ≥ 3"))
    assert "Experience 1, bullet 2" in str(caught.value)
    assert "Quillon" not in str(caught.value)


def test_other_failures_keep_their_own_message(monkeypatch):
    def fake(tex):
        raise CompileError("pdflatex was not found")

    monkeypatch.setattr(edit, "compile_pdf", fake)
    with pytest.raises(CompileError, match="pdflatex was not found"):
        edited_pdf(_doc())


# --- with a real pdflatex ----------------------------------------------------

try:
    find_engine()
    _HAS_TEX = True
except CompileError:
    _HAS_TEX = False


def real(test):
    skip = pytest.mark.skipif(not _HAS_TEX, reason="needs a real pdflatex; none on this machine")
    return pytest.mark.integration(skip(test))


def _text(pdf: bytes, tmp_path) -> str:
    tool = shutil.which("pdftotext")
    if tool is None:
        pytest.skip("needs pdftotext to read the page back")
    path = tmp_path / "resume.pdf"
    path.write_bytes(pdf)
    run = subprocess.run([tool, "-enc", "UTF-8", str(path), "-"], capture_output=True, check=True)
    return " ".join(run.stdout.decode("utf-8").split())


@real
@pytest.mark.parametrize("number", [3, 5, 8])  # full; no schools; no employers
def test_edited_content_round_trips_to_one_page(number):
    doc = facts_to_resume_document(SAMPLE_FACT_SETS[number])
    assert count_pages(edited_pdf(document_from_edits(doc.to_dict()))) == 1


@real
def test_symbols_print_as_typed(tmp_path):
    typed = r"p99 <50ms, a|b, List<T>, $5, 100% & #1 \write18{x} ~ ^ naïve “q” Łódź"
    text = _text(edited_pdf(_bullets(typed, "[draft] starts with a bracket")), tmp_path)
    assert typed in text
    assert "[draft] starts with a bracket" in text


@real
def test_a_long_resume_is_an_error():
    with pytest.raises(PageLimitError, match="longer than one page"):
        edited_pdf(_bullets(*["Wrote the runbook the team still uses."] * 80))


@real
@pytest.mark.parametrize(
    ("doc", "place"),
    [
        (
            _doc(projects=(ProjectEntry("fixture-cache", "2018", tools=("PostgreSQL",) * 14),)),
            "Project 1",
        ),
        (_bullets("Ok.", "See example.test/" + "x" * 130), "Experience 1, bullet 2"),
    ],
)
def test_a_line_that_would_run_off_the_page_is_an_error(doc, place):
    with pytest.raises(CompileError, match=f"too wide.*{place}"):
        edited_pdf(doc)
