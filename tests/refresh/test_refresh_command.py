"""The command, the real sources it wires up, the web reader and the printed schedule."""

from __future__ import annotations

import io
import subprocess
import sys
import types
from datetime import UTC, datetime
from email.message import Message
from pathlib import PurePosixPath, PureWindowsPath
from urllib.error import HTTPError

import pytest

from medici.fetch.allowlist import NotAllowed
from medici.fetch.ratelimit import RateLimiter
from medici.listings.models import RawListing
from medici.listings.store import list_live
from medici.refresh import __main__ as command
from medici.refresh.reader import HttpsReader, ResponseTooLarge
from medici.refresh.schedule import cron_line, windows_command
from medici.store.db import connect


def raw(source, url):
    return RawListing(source, "Example Robotics", "Intern", url, ("Toronto, ON",), None)


def broken():
    raise OSError("details")


# The command


def test_the_command_refreshes_and_reports_counts(tmp_path, capsys):
    path = tmp_path / "new folder" / "medici.db"
    sources = {
        "simplify": lambda: [raw("simplify", "https://jobs.example.test/1")],
        "canadian": broken,
    }
    code = command.main(["--db", str(path)], make_sources=lambda conn, now: sources)
    out = capsys.readouterr().out
    assert code == 0
    assert "simplify: 1 added" in out and "canadian: failed (OSError)" in out
    assert len(list_live(connect(path), now=datetime.now(UTC))) == 1


def test_the_command_fails_when_no_source_loaded(tmp_path):
    path = tmp_path / "medici.db"
    argv = ["--db", str(path)]
    assert command.main(argv, make_sources=lambda conn, now: {"simplify": broken}) == 1


def test_the_command_says_when_another_run_is_going(tmp_path, capsys):
    argv = ["--db", str(tmp_path / "medici.db")]
    codes = []

    def source():
        codes.append(command.main(argv, make_sources=lambda conn, now: {}))
        return []

    assert command.main(argv, make_sources=lambda conn, now: {"simplify": source}) == 0
    assert codes == [3]
    assert "already running" in capsys.readouterr().err


def test_the_database_can_be_set_once_for_every_command(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDICI_DB", str(tmp_path / "elsewhere.db"))
    command.main([], make_sources=lambda conn, now: {})
    assert (tmp_path / "elsewhere.db").exists()


@pytest.mark.integration
def test_printing_the_schedule_changes_nothing(tmp_path):
    done = subprocess.run(
        [sys.executable, "-m", "medici.refresh", "--schedule", "--db", str(tmp_path / "m.db")],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert "schtasks /Create" in done.stdout and "0 7 * * *" in done.stdout
    assert list(tmp_path.iterdir()) == []


# The real sources


def test_boards_are_asked_about_companies_seen_in_the_repositories(tmp_path, monkeypatch):
    lists = types.ModuleType("medici.sources.lists")
    boards = types.ModuleType("medici.sources.boards")
    lists.fetch_simplify = lambda get_text, *, now: [raw("simplify", "https://a.example.test/1")]
    lists.fetch_canadian = lambda get_text, *, now: [raw("canadian", "https://b.example.test/1")]
    boards.companies_from_links = lambda urls: sorted(urls)
    boards.fetch_boards = lambda get_text, companies, *, now: [
        raw("boards", f"{url}0") for url in companies
    ]
    monkeypatch.setitem(sys.modules, "medici.sources.lists", lists)
    monkeypatch.setitem(sys.modules, "medici.sources.boards", boards)
    path = tmp_path / "medici.db"
    assert command.main(["--db", str(path)]) == 0
    urls = {item.raw.url for item in list_live(connect(path), now=datetime.now(UTC))}
    assert urls == {f"https://{h}.example.test/{n}" for h in "ab" for n in (1, 10)}


def test_boards_with_no_company_to_ask_about_are_a_failure(tmp_path, monkeypatch, capsys):
    boards = types.ModuleType("medici.sources.boards")
    boards.companies_from_links = lambda urls: []
    boards.fetch_boards = lambda get_text, companies, *, now: []
    lists = types.ModuleType("medici.sources.lists")
    lists.fetch_simplify = lists.fetch_canadian = lambda get_text, *, now: broken()
    monkeypatch.setitem(sys.modules, "medici.sources.lists", lists)
    monkeypatch.setitem(sys.modules, "medici.sources.boards", boards)
    assert command.main(["--db", str(tmp_path / "medici.db")]) == 1
    assert "boards: failed" in capsys.readouterr().out


# The web reader


class Web:
    """Stands in for the network: answers by URL and records what was asked."""

    def __init__(self, **pages):
        self.pages = {f"https://feeds.example.test/{k}": v for k, v in pages.items()}
        self.asked = []

    def __call__(self, request, timeout):
        self.asked.append(request.full_url)
        body = self.pages.get(request.full_url)
        if body is None:
            raise HTTPError(request.full_url, 404, "Not Found", Message(), None)
        return io.BytesIO(body)


def reader(web, **options):
    slept = []
    limiter = RateLimiter(clock=lambda: 0.0, sleep=slept.append)
    hosts = frozenset({"feeds.example.test"})
    return HttpsReader(hosts, limiter=limiter, urlopen=web, **options), slept


def test_reader_returns_text_and_waits_between_requests():
    get_text, slept = reader(Web(a="Café".encode()))
    assert get_text("https://feeds.example.test/a") == "Café"
    get_text("https://feeds.example.test/a")
    assert slept == [1.0, 1.0]  # after robots.txt, then after the first page


def test_reader_obeys_robots():
    web = Web(a=b"secret")
    web.pages["https://feeds.example.test/robots.txt"] = b"User-agent: *\nDisallow: /a"
    get_text, _ = reader(web)
    with pytest.raises(PermissionError):
        get_text("https://feeds.example.test/a")
    assert web.asked == ["https://feeds.example.test/robots.txt"]


@pytest.mark.parametrize(
    "url",
    [
        "http://feeds.example.test/a",
        "https://other.example.test/a",
        "https://feeds.example.test:8443/a",
        "file:///etc/hosts",
    ],
)
def test_reader_refuses_other_places(url):
    web = Web()
    get_text, _ = reader(web)
    with pytest.raises(NotAllowed):
        get_text(url)
    assert web.asked == []


def test_reader_refuses_a_huge_answer():
    get_text, _ = reader(Web(a=b"12345"), max_bytes=4)
    with pytest.raises(ResponseTooLarge):
        get_text("https://feeds.example.test/a")


# The printed schedule


def test_windows_command_quotes_paths_with_spaces():
    python = PureWindowsPath(r"C:\My Apps\python.exe")
    line = windows_command(python, PureWindowsPath(r"C:\My Data\medici.db"))
    assert line == (
        r'schtasks /Create /TN "Medici refresh" /SC DAILY /ST 07:00 '
        r'/TR "\"C:\My Apps\python.exe\" -m medici.refresh --db \"C:\My Data\medici.db\""'
    )


def test_cron_line_quotes_paths_and_escapes_percent():
    line = cron_line(PurePosixPath("/opt/my apps/python"), PurePosixPath("/data/50%/medici.db"))
    assert line == r"0 7 * * * '/opt/my apps/python' -m medici.refresh --db /data/50\%/medici.db"
