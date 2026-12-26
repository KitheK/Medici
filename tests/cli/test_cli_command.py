"""The command from the outside: messages, exit codes and the demo."""

import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from medici.cli.__main__ import build_parser, main
from medici.cli.review import Stages
from medici.fetch import Fetcher
from medici.model import FakeModelClient

ROOT = Path(__file__).resolve().parents[2]
POSTINGS = ROOT / "fixtures" / "postings"
SOURCED = POSTINGS / "02_reliability_engineer.txt"


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def test_review_is_the_only_command():
    actions = [a for a in build_parser()._actions if a.dest == "command"]
    assert list(actions[0].choices) == ["review"]


def test_normal_run_without_a_key_stops_and_never_uses_fake_data(capsys):
    assert main(["review", str(SOURCED)]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert "ANTHROPIC_API_KEY" in err and "--demo" in err


def test_the_key_of_the_chosen_provider_is_named(monkeypatch, capsys):
    monkeypatch.setenv("MEDICI_MODEL_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert main(["review", str(SOURCED)]) == 1
    err = capsys.readouterr().err
    assert "OPENAI_API_KEY is missing" in err and "ANTHROPIC" not in err


def test_missing_file_message_does_not_repeat_the_path(tmp_path, capsys):
    assert main(["review", str(tmp_path / "Marisol-Quenby.txt")]) == 1
    err = capsys.readouterr().err
    assert "could not be read" in err and "Marisol" not in err


@pytest.mark.parametrize("content", [b"", b"  \n", b"\xff\xfe\x00bad"])
def test_empty_or_non_text_file(tmp_path, capsys, content):
    path = tmp_path / "posting.txt"
    path.write_bytes(content)
    assert main(["review", str(path)]) == 1
    assert capsys.readouterr().err.startswith("medici: ")


def test_unexpected_error_shows_no_trace_and_no_details(capsys):
    def explode():
        raise RuntimeError("Marisol Quenby")

    assert main(["review", str(SOURCED)], make_stages=explode) == 1
    out, err = capsys.readouterr()
    assert "Traceback" not in err and "Marisol" not in out + err
    assert "RuntimeError" in err


@pytest.mark.integration
def test_unencodable_names_do_not_crash_a_windows_console():
    # a cp1252 pipe is what Windows gives a redirected command
    code = (
        "import sys\n"
        "from medici.cli.__main__ import main\n"
        "from medici.cli.review import Stages\n"
        "from medici.fetch import Page\n"
        "from medici.model import FakeModelClient\n"
        "n = 'Marisol \\u5f20'\n"
        "d = 'brightloom.example.test'\n"
        "c = FakeModelClient([{'company': '', 'domain': d, 'title': '', 'team_text': '',"
        " 'named_contact': ''}, {'contacts': [{'name': n, 'role_text': '', 'excerpt': n}]}])\n"
        "class F:\n"
        "    def get(self, url): return Page(n, url, 0.0)\n"
        "sys.exit(main(['review', sys.argv[1]], make_stages=lambda: Stages(client=c, fetcher=F())))"
    )
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
    path = POSTINGS / "02_reliability_engineer.txt"
    done = subprocess.run([sys.executable, "-c", code, str(path)], capture_output=True, env=env)
    assert done.returncode == 0, done.stderr
    assert b"Marisol ?" in done.stdout


@pytest.mark.integration
def test_demo_prints_a_sourced_card_as_a_subprocess(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    done = subprocess.run(
        [sys.executable, "-m", "medici.cli", "review", "--demo", str(SOURCED)],
        capture_output=True,
        text=True,
        env=env,
        cwd=tmp_path,  # works from any folder
    )
    assert done.returncode == 0, done.stderr
    assert done.stderr == ""
    assert done.stdout.startswith("DEMO")
    assert "invented" in done.stdout.splitlines()[0]
    assert "links stop working" in done.stdout.splitlines()[1]
    assert done.stdout.count("Source: http://127.0.0.1:") == 3
    assert done.stdout.count("Excerpt: ") == 3
    assert "suspected" in done.stdout


@pytest.mark.integration
def test_demo_connects_only_to_this_computer(monkeypatch, capsys):
    real_connect = socket.socket.connect
    hosts = []

    def connect(self, address):
        hosts.append(address[0])
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    assert main(["review", "--demo", str(SOURCED)]) == 0
    assert set(hosts) == {"127.0.0.1"}


@pytest.mark.integration
def test_demo_posting_without_a_domain(capsys):
    assert main(["review", "--demo", str(POSTINGS / "01_brightloom_intern.txt")]) == 1
    assert "no company web domain" in capsys.readouterr().err


def test_demo_never_shows_fixture_people_for_another_company(capsys):
    assert main(["review", "--demo", str(POSTINGS / "03_no_named_contact.txt")]) == 1
    out, err = capsys.readouterr()
    assert "Source:" not in out
    assert "demo site" in err


def test_demo_refuses_a_posting_it_does_not_know(tmp_path, capsys):
    path = tmp_path / "mine.txt"
    path.write_text("Engineer at brightloom.example.test")
    assert main(["review", "--demo", str(path)]) == 1
    assert "fixtures/postings" in capsys.readouterr().err


@pytest.mark.integration
def test_real_robots_block_on_the_fixture_site(capsys):
    from fixtures.serve import start_in_thread

    server, base = start_in_thread()
    reply = {
        "company": "",
        "domain": "careers.brightloom.example.test",
        "title": "",
        "team_text": "",
        "named_contact": "",
    }
    try:
        stages = Stages(
            client=FakeModelClient([reply]),
            fetcher=Fetcher(allow_fixture_hosts=True),
            start_url_for=lambda domain: f"{base}/private/",
        )
        assert main(["review", str(SOURCED)], make_stages=lambda: stages) == 1
    finally:
        server.shutdown()
    assert "robots.txt" in capsys.readouterr().err
