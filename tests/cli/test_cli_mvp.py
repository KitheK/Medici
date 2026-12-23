"""E2-8: one command turns a fixture posting into a review card and a one-page resume PDF.

Runs the demo (fixture site on this computer, fake model), so no key and no internet are needed.
Without a LaTeX engine the PDF step is replaced by a stand-in, and one test needs the real one.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from medici.cli import demo
from medici.cli import resume as cli_resume
from medici.cli.__main__ import main
from medici.email.label import UNVERIFIED, EmailGuess
from medici.optout.service import opt_out
from medici.resume.compile.compiler import CompileError, count_pages, find_engine
from medici.store.db import connect, init_schema
from medici.store.suppression import SUPPRESSION_KEY_ENV

POSTINGS = Path(__file__).resolve().parents[2] / "fixtures" / "postings"
POSTING = POSTINGS / "02_reliability_engineer.txt"
KEY = "test-only-suppression-key-32-bytes-min!!"
ONE_PAGE = (  # the smallest PDF with one page, for when no LaTeX engine is installed
    b"%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
    b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
    b"3 0 obj << /Type /Page /Parent 2 0 R >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n"
)


@pytest.fixture
def stand_in_pdf(monkeypatch):
    made = []

    def compile_pdf(tex: str, **_kwargs) -> bytes:
        made.append(tex)
        return ONE_PAGE

    monkeypatch.setattr(cli_resume, "compile_pdf", compile_pdf)
    return made


def _people(card: str) -> list[str]:
    return re.findall(r"^\d+\. (.+?) \(", card, re.MULTILINE)


def _run(capsys, *args: str) -> tuple[int, str, str]:
    code = main(["review", "--demo", str(POSTING), *args])
    out, err = capsys.readouterr()
    return code, out, err


def test_one_command_gives_a_card_of_at_most_three_people_and_a_resume(
    tmp_path, capsys, stand_in_pdf
):
    code, out, _ = _run(capsys, "--out", str(tmp_path))
    assert code == 0

    people = _people(out)
    assert 1 <= len(people) <= 3
    assert out.count("suspected recruiter") <= 1
    blocks = out.split("\n\n")
    for name in people:
        block = next(b for b in blocks if name in b)
        assert re.search(r"Source: https?://\S+", block)
        assert re.search(r"Email: (\S+@\S+ \(unverified guess\)|no guess \(.+\))", block)
    assert "not ranked" not in out  # ranked against the posting
    assert "opt-out list was not checked" not in out

    resume = re.search(r"^Resume: (.+\.pdf)$", out, re.MULTILINE)
    assert resume, out
    pdf = Path(resume.group(1))
    assert pdf.parent.resolve() == tmp_path.resolve()
    assert count_pages(pdf.read_bytes()) == 1
    assert stand_in_pdf and "\\documentclass" in stand_in_pdf[0]


def test_an_opted_out_person_never_appears_in_the_card(tmp_path, capsys, monkeypatch, stand_in_pdf):
    monkeypatch.setenv(SUPPRESSION_KEY_ENV, KEY)
    _, before, _ = _run(capsys, "--out", str(tmp_path))
    first = _people(before)[0]

    database = tmp_path / "medici.db"
    conn = connect(str(database))
    init_schema(conn)
    opt_out(conn, first, company="Brightloom Robotics", key=KEY.encode())
    conn.close()

    code, after, _ = _run(capsys, "--out", str(tmp_path), "--database", str(database))
    assert code == 0
    assert first not in after
    assert _people(after)  # the others are still shown


def _guess_everyone(name, domain, _pages, *, mx_lookup):  # noqa: ARG001
    local = ".".join(name.lower().split())
    return EmailGuess(
        address=f"{local}@brightloom.example.test",
        label=UNVERIFIED,
        evidence_urls=("https://brightloom.example.test/team/",),
        has_mx=None,
    )


def test_an_opt_out_by_address_alone_is_honoured_too(tmp_path, capsys, monkeypatch, stand_in_pdf):
    # The fixture site publishes too few addresses for a real guess, so every person gets one here.
    monkeypatch.setattr(demo, "guess_email", _guess_everyone)
    monkeypatch.setenv(SUPPRESSION_KEY_ENV, KEY)
    _, before, _ = _run(capsys, "--out", str(tmp_path))
    guessed = re.search(r"^\d+\. (.+?) \(.*?Email: (\S+@\S+) \(unverified", before, re.M | re.S)
    assert guessed, before
    name, address = guessed.groups()

    database = tmp_path / "medici.db"
    conn = connect(str(database))
    init_schema(conn)
    opt_out(conn, address, key=KEY.encode())
    conn.close()

    _, after, _ = _run(capsys, "--out", str(tmp_path), "--database", str(database))
    assert name not in after and address not in after


def test_a_named_database_needs_the_opt_out_key(tmp_path, capsys, monkeypatch, stand_in_pdf):
    monkeypatch.delenv(SUPPRESSION_KEY_ENV, raising=False)
    code, out, err = _run(capsys, "--database", str(tmp_path / "medici.db"))
    assert code == 1
    assert "Source:" not in out
    assert SUPPRESSION_KEY_ENV in err


def test_without_latex_the_card_still_comes_and_says_why_there_is_no_pdf(
    tmp_path, capsys, monkeypatch
):
    def no_engine(_tex, **_kwargs):
        raise CompileError("pdflatex was not found; install MiKTeX or TeX Live")

    monkeypatch.setattr(cli_resume, "compile_pdf", no_engine)
    code, out, _ = _run(capsys, "--out", str(tmp_path))
    assert code == 0
    assert _people(out)
    assert "Resume: not made (pdflatex was not found" in out
    assert list(tmp_path.iterdir()) == []


def test_a_real_run_needs_the_opt_out_key_before_anything_is_read(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-never-sent")
    monkeypatch.delenv(SUPPRESSION_KEY_ENV, raising=False)
    code = main(["review", str(POSTING), "--database", str(tmp_path / "m.db")])
    out, err = capsys.readouterr()
    assert code == 1
    assert out == ""
    assert SUPPRESSION_KEY_ENV in err


@pytest.mark.integration
def test_the_resume_is_a_real_one_page_pdf(tmp_path, capsys):
    try:
        find_engine()
    except CompileError:
        pytest.skip("no LaTeX engine on this computer")
    code, out, _ = _run(capsys, "--out", str(tmp_path))
    assert code == 0
    pdf = Path(re.search(r"^Resume: (.+\.pdf)$", out, re.MULTILINE).group(1))
    assert count_pages(pdf.read_bytes()) == 1
