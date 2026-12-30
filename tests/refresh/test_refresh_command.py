"""The command, the real sources it wires up, the web reader and the printed schedule."""

from __future__ import annotations

import io
import sqlite3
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
from medici.sources.postings import read as _postings  # noqa: F401 - before boards is faked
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
    assert command.main([], make_sources=lambda conn, now: {"simplify": list}) == 0
    assert (tmp_path / "elsewhere.db").exists()


def test_at_start_up_the_command_runs_only_a_missed_refresh(tmp_path, capsys):
    argv = ["--db", str(tmp_path / "medici.db"), "--if-due"]
    built = []

    def sources(conn, now):
        built.append(now)
        return {"simplify": lambda: [raw("simplify", "https://jobs.example.test/1")]}

    assert command.main(argv, make_sources=sources) == 0
    assert "simplify: 1 added" in capsys.readouterr().out
    assert command.main(argv, make_sources=sources) == 0
    assert "not due" in capsys.readouterr().out
    assert len(built) == 1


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
    assert "/SC ONLOGON" in done.stdout and "@reboot" in done.stdout
    assert list(tmp_path.iterdir()) == []


# The real sources


LIST_FILE = "https://raw.githubusercontent.com/example/list.json"


class Feeds:
    """A fake reader for the real sources: counts what was read."""

    def __init__(self):
        self.asked = []

    def __call__(self, url):
        self.asked.append(url)
        return url


def fake_sources(monkeypatch, links):
    """Fake medici.sources modules with the shape of stream H's real ones."""
    lists = types.ModuleType("medici.sources.lists")
    boards = types.ModuleType("medici.sources.boards")

    def read_list(get_text, url):
        get_text(LIST_FILE)
        return [raw("simplify", url)]

    lists.fetch_simplify = lambda get_text, *, now: read_list(get_text, "https://a.example.test/1")
    lists.fetch_canadian = lambda get_text, *, now: read_list(get_text, "https://b.example.test/1")
    lists.simplify_links = lambda get_text, *, now: get_text(LIST_FILE) and dict(links)
    lists.canadian_links = lambda get_text: get_text(LIST_FILE) and {}

    class BoardSchedule:
        def __init__(self, conn):
            self.conn = conn

    def fetch_boards(get_text, companies, *, now, schedule):
        assert isinstance(schedule.conn, sqlite3.Connection)
        return [raw("boards", f"{url}0") for url in companies]

    boards.BoardSchedule = BoardSchedule
    boards.companies_from_links = lambda found: sorted(found)
    boards.fetch_boards = fetch_boards
    monkeypatch.setitem(sys.modules, "medici.sources.lists", lists)
    monkeypatch.setitem(sys.modules, "medici.sources.boards", boards)


class Pages:
    """Every posting's own page has a description."""

    opened = []

    def description(self, url):
        self.opened.append(url)
        return "You will write Python."


def run_real_sources(path, feeds):
    return command.main(
        ["--db", str(path)],
        make_sources=lambda conn, now: command.real_sources(
            conn, now, get_text=feeds, new_reader=Pages
        ),
    )


def test_boards_are_asked_about_every_company_in_the_repositories(tmp_path, monkeypatch):
    links = {"https://c.example.test/1": "Example Robotics", "https://d.example.test/1": "Sample"}
    fake_sources(monkeypatch, links)
    feeds = Feeds()
    path = tmp_path / "medici.db"
    assert run_real_sources(path, feeds) == 0
    urls = {item.raw.url for item in list_live(connect(path), now=datetime.now(UTC))}
    expected = {"https://a.example.test/1", "https://b.example.test/1"}
    assert urls == expected | {f"{url}0" for url in links}
    assert feeds.asked == [LIST_FILE]  # the list file is read once a run


def test_what_came_without_a_description_gets_one_from_its_own_page(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(Pages, "opened", [])
    path = tmp_path / "medici.db"
    fake_sources(monkeypatch, {"https://c.example.test/1": "Example Robotics"})
    assert run_real_sources(path, Feeds()) == 0
    rows = list_live(connect(path), now=datetime.now(UTC))
    assert rows and {row.raw.description for row in rows} == {"You will write Python."}
    assert sorted(Pages.opened) == sorted(row.raw.url for row in rows)
    assert f"postings: {len(rows)} descriptions added" in capsys.readouterr().out


def test_the_day_is_not_done_when_only_descriptions_could_be_added(tmp_path):
    sources = {"simplify": broken, "postings": list}
    argv = ["--db", str(tmp_path / "medici.db")]
    assert command.main(argv, make_sources=lambda conn, now: sources) == 1


def test_boards_with_no_company_to_ask_about_are_a_failure(tmp_path, monkeypatch, capsys):
    fake_sources(monkeypatch, {})
    assert run_real_sources(tmp_path / "medici.db", Feeds()) == 0
    assert "boards: failed (LookupError)" in capsys.readouterr().out


def test_a_failed_read_is_not_remembered():
    calls = []

    def flaky(url):
        calls.append(url)
        if len(calls) == 1:
            raise TimeoutError
        return "text"

    get_text = command.remember_lists(flaky)
    with pytest.raises(TimeoutError):
        get_text(LIST_FILE)
    assert get_text(LIST_FILE) == get_text(LIST_FILE) == "text"
    get_text("https://boards-api.greenhouse.io/v1/boards/x/jobs")
    get_text("https://boards-api.greenhouse.io/v1/boards/x/jobs")
    assert len(calls) == 4


# The web reader


class Web:
    """Stands in for the network: answers by URL and records what was asked."""

    def __init__(self, redirects=None, **pages):
        self.pages = {f"https://feeds.example.test/{k}": v for k, v in pages.items()}
        self.redirects = redirects or {}
        self.asked = []

    def __call__(self, request, timeout):
        self.asked.append(request.full_url)
        if request.full_url in self.redirects:
            headers = Message()
            headers["Location"] = self.redirects[request.full_url]
            raise HTTPError(request.full_url, 301, "Moved", headers, None)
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


ROBOTS = "https://feeds.example.test/robots.txt"


def test_reader_follows_robots_moved_within_the_allowed_hosts():
    web = Web({ROBOTS: "https://feeds.example.test/rules"}, a=b"ok", rules=b"User-agent: *")
    get_text, _ = reader(web)
    assert get_text("https://feeds.example.test/a") == "ok"


def test_robots_moved_elsewhere_blocks_the_host():
    web = Web({ROBOTS: "https://other.example.test/robots.txt"}, a=b"ok")
    get_text, _ = reader(web)
    with pytest.raises(PermissionError):
        get_text("https://feeds.example.test/a")
    assert "https://other.example.test/robots.txt" not in web.asked


def test_reader_does_not_follow_a_redirected_page():
    web = Web({"https://feeds.example.test/a": "https://feeds.example.test/b"}, b=b"ok")
    get_text, _ = reader(web)
    with pytest.raises(HTTPError):
        get_text("https://feeds.example.test/a")


def test_reader_refuses_a_huge_answer():
    get_text, _ = reader(Web(a=b"12345"), max_bytes=4)
    with pytest.raises(ResponseTooLarge):
        get_text("https://feeds.example.test/a")


# The printed schedule


def test_start_up_commands_run_only_a_missed_refresh():
    python, database = PureWindowsPath(r"C:\py.exe"), PureWindowsPath(r"C:\m.db")
    assert windows_command(python, database, at_logon=True) == (
        r'schtasks /Create /TN "Medici refresh at logon" /SC ONLOGON '
        r'/TR "\"C:\py.exe\" -m medici.refresh --db \"C:\m.db\" --if-due"'
    )
    line = cron_line(PurePosixPath("/py"), PurePosixPath("/m.db"), at_boot=True)
    assert line == "@reboot /py -m medici.refresh --db /m.db --if-due"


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
