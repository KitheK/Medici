"""E2-8: one command turns a fixture posting into a review card and a one-page resume PDF.

Runs the demo (fixture site on this computer, fake model), so no key and no internet are needed.
The PDF step is a stand-in in these tests (CI has no LaTeX); one integration test uses the real
engine and is skipped without it.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from medici.cli import demo
from medici.cli import resume as cli_resume
from medici.cli.__main__ import main
from medici.email.label import UNVERIFIED, EmailGuess
from medici.model import FakeModelClient
from medici.optout.service import opt_out
from medici.resume.compile.compiler import CompileError, count_pages, find_engine
from medici.store.db import connect, init_schema
from medici.store.suppression import SUPPRESSION_KEY_ENV

# These start the fixture site on this computer, so they run with the integration tests too.
pytestmark = pytest.mark.integration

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
    assert "Address format from: https://brightloom.example.test/team/" in before

    database = tmp_path / "medici.db"
    conn = connect(str(database))
    init_schema(conn)
    opt_out(conn, address, key=KEY.encode())
    conn.close()

    _, after, _ = _run(capsys, "--out", str(tmp_path), "--database", str(database))
    assert name not in after and address not in after


def _database(tmp_path, *opted_out: tuple[str, str | None]) -> Path:
    """A Medici database whose opt-out list holds these (identifier, company) pairs."""
    database = tmp_path / "medici.db"
    conn = connect(str(database))
    init_schema(conn)
    for identifier, company in opted_out:
        opt_out(conn, identifier, company=company, key=KEY.encode())
    conn.close()
    return database


def test_a_named_database_needs_the_opt_out_key(tmp_path, capsys, monkeypatch, stand_in_pdf):
    database = _database(tmp_path)
    monkeypatch.delenv(SUPPRESSION_KEY_ENV, raising=False)
    code, out, err = _run(capsys, "--database", str(database))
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


def test_an_address_the_page_shows_is_checked_even_without_a_guess(
    tmp_path, capsys, monkeypatch, stand_in_pdf
):
    """Opted out by address alone, and the page prints that address: no guess is made (too few
    examples), yet the person must not appear, and neither must the address."""
    address = "marisol.quenby@brightloom.example.test"
    team = [(n, r) for n, r in demo._TEAM if n != "Marisol Quenby"]
    monkeypatch.setattr(
        demo, "_TEAM", (("Marisol Quenby", f"Technical Recruiter. Reach her at {address}"), *team)
    )
    monkeypatch.setenv(SUPPRESSION_KEY_ENV, KEY)
    _, before, _ = _run(capsys, "--out", str(tmp_path))
    assert address in before and "Email: no guess" in before  # the case Cursor described

    database = _database(tmp_path, (address, None))
    code, after, _ = _run(capsys, "--out", str(tmp_path), "--database", str(database))
    assert code == 0
    assert "Marisol Quenby" not in after and address not in after
    assert _people(after)


def _review_of(excerpts: dict[str, str], opted_out):
    """run_review on one page holding these excerpts, with ``opted_out(PersonKey)`` as the list."""
    from medici.cli.review import Stages, run_review
    from medici.fetch import Page

    page = " ".join(excerpts.values())
    replies = [
        {
            "company": "Brightloom Robotics",
            "domain": "brightloom.example.test",
            "title": "Engineer",
            "team_text": "",
            "named_contact": "",
        },
        {
            "contacts": [
                {"name": name, "role_text": "Engineer", "excerpt": excerpt}
                for name, excerpt in excerpts.items()
            ]
        },
    ]

    class OnePage:
        def get(self, url):
            return Page(page, url, 0.0)

    stages = Stages(
        client=FakeModelClient(replies), fetcher=OnePage(), is_person_suppressed=opted_out
    )
    return run_review("Engineer at Brightloom Robotics, brightloom.example.test", stages)


MARISOL_ADDRESS = "marisol.quenby@brightloom.example.test"
EXCERPTS = {
    "Marisol Quenby": f"Marisol Quenby Technical Recruiter, {MARISOL_ADDRESS}.",
    "Tobias Wrenfield": "Tobias Wrenfield Senior Engineer, mentored by Marisol Quenby.",
    "Dov Harkness": "Dov Harkness Engineering Manager; ask Quenby about hiring.",
    "Pilar Oakhaven": f"Pilar Oakhaven Designer; intros via {MARISOL_ADDRESS}.",
    "Ines Calderbrook": "Ines Calderbrook Software Engineer, Fleet Software.",
}


@pytest.mark.parametrize(
    "opted_out",
    [
        lambda who: who.name == "Marisol Quenby",  # by name and company
        lambda who: (who.email or "").lower() == MARISOL_ADDRESS,  # by address alone
    ],
    ids=["by-name", "by-address"],
)
def test_nobody_whose_excerpt_names_an_opted_out_person_is_shown(opted_out):
    """Excerpts stay exact, so a person quoting the opted-out one, by full name, surname or
    address, is dropped rather than shown with words cut out."""
    review = _review_of(EXCERPTS, opted_out)
    assert [p.contact.name for p in review.people] == ["Ines Calderbrook"]
    shown = repr(review.people)
    assert "Quenby" not in shown and "marisol" not in shown.lower()


def test_a_database_that_does_not_exist_is_refused_not_created(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv(SUPPRESSION_KEY_ENV, KEY)
    missing = tmp_path / "typo.db"
    code, out, err = _run(capsys, "--database", str(missing))
    assert code == 1 and "Source:" not in out
    assert "No Medici database" in err
    assert not missing.exists()


class _FixtureSite:
    """Serves the fixture team page at https://<company>/team/, as the real fetcher would."""

    def __init__(self, *_args, **_kwargs):
        self.urls = []

    def get(self, url):
        from medici.fetch import Page
        from medici.fetch.html import html_to_markdown

        self.urls.append(url)
        html = (POSTINGS.parent / "site" / "team" / "index.html").read_text(encoding="utf-8")
        return Page(html_to_markdown(html), url, 0.0)


def test_a_real_run_wires_ranking_opt_outs_guesses_and_the_resume(
    tmp_path, capsys, monkeypatch, stand_in_pdf
):
    """``default_stages`` itself, with only the model, the network and MX replaced."""
    import json

    from medici.cli import __main__ as cli_main

    replies = demo._model_replies(POSTING.read_text(encoding="utf-8"))
    client = FakeModelClient(replies)
    monkeypatch.setattr(cli_main.AnthropicModelClient, "from_env", staticmethod(lambda: client))
    monkeypatch.setattr(cli_main, "shared_company_fetcher", _FixtureSite)
    monkeypatch.setattr(cli_main, "lookup_mx", lambda _domain: True)
    monkeypatch.setenv(SUPPRESSION_KEY_ENV, KEY)
    facts = tmp_path / "facts.json"
    facts.write_text(json.dumps(demo.DEMO_FACTS.to_dict(with_contact=True)), encoding="utf-8")
    database = _database(tmp_path, ("Tobias Wrenfield", "Brightloom Robotics"))

    code = main(
        [
            "review",
            str(POSTING),
            "--facts",
            str(facts),
            "--out",
            str(tmp_path),
            "--database",
            str(database),
        ]
    )
    out, err = capsys.readouterr()
    assert code == 0, err
    assert "suspected recruiter" in out  # ranked
    assert "Tobias Wrenfield" not in out  # opt-out checked on the user's database
    assert "opt-out list was not checked" not in out
    assert re.search(r"Email: (\S+@\S+ \(unverified guess\)|no guess \(.+\))", out)
    assert re.search(r"^Resume: .+\.pdf$", out, re.MULTILINE)


def test_a_facts_file_that_is_not_an_object_is_refused_plainly(tmp_path, capsys, monkeypatch):
    from medici.cli import __main__ as cli_main

    monkeypatch.setattr(
        cli_main.AnthropicModelClient, "from_env", staticmethod(lambda: FakeModelClient([]))
    )
    monkeypatch.setenv(SUPPRESSION_KEY_ENV, KEY)
    facts = tmp_path / "facts.json"
    facts.write_text("[1, 2, 3]", encoding="utf-8")
    code = main(["review", str(POSTING), "--facts", str(facts)])
    assert code == 1
    assert "facts file could not be read" in capsys.readouterr().err


def test_by_default_the_resume_goes_where_git_ignores_it(tmp_path, capsys, stand_in_pdf):
    import subprocess

    code, out, _ = _run(capsys)  # no --out; the tests run from a temporary folder
    assert code == 0
    pdf = Path(re.search(r"^Resume: (.+\.pdf)$", out, re.MULTILINE).group(1))
    assert pdf.parent.resolve() == (tmp_path / "data" / "resumes").resolve()
    repo = Path(__file__).resolve().parents[2]
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", "data/resumes/resume.pdf"], cwd=repo, check=False
    )
    assert ignored.returncode == 0  # .gitignore keeps /data/ out of the repository


def test_a_real_run_may_read_the_postings_own_domain_and_no_other():
    """``Fetcher()`` alone allows only test hosts, so a real posting would never be read."""
    from types import SimpleNamespace

    from medici.cli import __main__ as cli_main
    from medici.fetch import NotAllowed

    args = SimpleNamespace(facts=None, out=Path("."), database=None)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(cli_main.AnthropicModelClient, "from_env", staticmethod(lambda: None))
        patch.setattr(cli_main, "opt_out_database", lambda path: Path(":memory:"))
        patch.setenv(SUPPRESSION_KEY_ENV, KEY)
        with cli_main.default_stages(args) as stages:
            fetcher = stages.fetcher_for("careers.realcompany.example")
    assert fetcher._company_hosts == {  # noqa: SLF001
        "careers.realcompany.example",
        "www.careers.realcompany.example",
    }
    with pytest.raises(NotAllowed):
        fetcher.get("https://elsewhere.example/team/")


@pytest.mark.parametrize(
    "domain",
    [
        "127.0.0.1",
        "127.1",
        "0x7f.1",
        "10.0.0.1.",
        "169.254.169.254",
        "[::1]",
        "localhost",
        "intranet",
        "files.local",
        "linkedin.com",
        "www.linkedin.com",
        "ca.linkedin.com",
    ],
)
def test_a_posting_cannot_point_a_real_run_at_a_local_address_or_linkedin(domain):
    from medici.cli.__main__ import company_fetcher
    from medici.cli.review import ReviewError

    with pytest.raises(ReviewError):
        company_fetcher(domain)


def test_the_review_command_and_research_share_one_check():
    from medici.cli import __main__ as cli_main
    from medici.fetch import company
    from medici.research import run

    assert cli_main.shared_company_fetcher is company.company_fetcher
    assert run.company_fetcher is company.company_fetcher


@pytest.mark.parametrize("domain", ["127.0.0.1", "files.local", "linkedin.com"])
def test_a_refused_domain_is_explained_and_nothing_is_looked_up(domain, monkeypatch):
    """The whole review, with the fetcher a real run uses."""
    from medici.cli.__main__ import company_fetcher
    from medici.cli.review import ReviewError, Stages, run_review

    def no_lookup(*_args, **_kwargs):
        raise AssertionError("a name was looked up")

    monkeypatch.setattr("medici.fetch.connect.socket.getaddrinfo", no_lookup)
    fields = {"company": "", "domain": domain, "title": "", "team_text": "", "named_contact": ""}
    stages = Stages(client=FakeModelClient([fields]), fetcher=None, fetcher_for=company_fetcher)
    with pytest.raises(ReviewError, match="not read"):
        run_review(f"Software intern. Apply at {domain}", stages)


def test_a_public_name_that_leads_to_this_computer_is_not_read(monkeypatch):
    import socket

    from medici.cli.__main__ import company_fetcher
    from medici.cli.review import ReviewError, Stages, run_review

    def leads_here(_host, port, *_args, **_kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]

    def no_connection(*_args, **_kwargs):
        raise AssertionError("connected")

    monkeypatch.setattr("medici.fetch.connect.socket.getaddrinfo", leads_here)
    monkeypatch.setattr("medici.fetch.connect.socket.create_connection", no_connection)
    fields = {
        "company": "",
        "domain": "realcompany.example",
        "title": "",
        "team_text": "",
        "named_contact": "",
    }
    stages = Stages(client=FakeModelClient([fields]), fetcher=None, fetcher_for=company_fetcher)
    with pytest.raises(ReviewError, match="not fetched"):
        run_review("Software intern at realcompany.example", stages)


def test_www_and_the_bare_name_are_the_same_site():
    from medici.cli.__main__ import company_fetcher
    from medici.fetch.allowlist import assert_allowed

    fetcher = company_fetcher("www.realcompany.example")
    for url in ("https://realcompany.example/team/", "https://www.realcompany.example/team/"):
        assert_allowed(url, company_hosts=fetcher._company_hosts)  # noqa: SLF001


def test_an_address_with_accents_is_checked_too():
    review = _review_of(
        {
            "José Ortega": "José Ortega Recruiter, josé.ortega@brightloom.example.test",
            "Ines Calderbrook": "Ines Calderbrook Software Engineer, Fleet Software.",
        },
        lambda who: (who.email or "") == "josé.ortega@brightloom.example.test",
    )
    assert [p.contact.name for p in review.people] == ["Ines Calderbrook"]


def test_a_name_the_model_did_not_list_is_still_caught():
    """Only Tobias is extracted; his excerpt names Marisol, who opted out by name."""
    review = _review_of(
        {
            "Tobias Wrenfield": "Tobias Wrenfield Senior Engineer, mentored by Marisol Quenby.",
            "Ines Calderbrook": "Ines Calderbrook Software Engineer, Fleet Software.",
        },
        lambda who: who.name == "Marisol Quenby",
    )
    assert [p.contact.name for p in review.people] == ["Ines Calderbrook"]


@pytest.mark.parametrize(
    "written", ["Jose Ortega", "Jos\u00e9 Ortega", "Jose\u0301 Ortega", "Jo\u00adse Ortega"]
)
def test_accents_and_soft_hyphens_do_not_hide_a_name(written):
    review = _review_of(
        {
            "José Ortega": "José Ortega Recruiter.",
            "Tobias Wrenfield": f"Tobias Wrenfield Engineer, works with {written}.",
            "Ines Calderbrook": "Ines Calderbrook Software Engineer, Fleet Software.",
        },
        lambda who: (who.name or "") == "José Ortega",
    )
    assert [p.contact.name for p in review.people] == ["Ines Calderbrook"]


def test_the_demo_refuses_your_own_facts_rather_than_ignoring_them(tmp_path, capsys):
    from medici.cli.__main__ import main

    facts = tmp_path / "mine.json"
    facts.write_text("{}", encoding="utf-8")
    posting = POSTINGS / "02_reliability_engineer.txt"
    assert main(["review", "--demo", "--facts", str(facts), str(posting)]) == 1
    assert "cannot take --facts" in capsys.readouterr().err
