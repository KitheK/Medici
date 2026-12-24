"""``python -m medici.network``: re-check the saved people, or print how to do so every week."""

from __future__ import annotations

import shlex
import subprocess
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import PurePosixPath, PureWindowsPath

import pytest

from medici.fetch import NotAllowed, Page
from medici.listings.models import ListingPerson
from medici.network import LOCAL_OWNER
from medici.network.__main__ import main
from medici.network.save import SaveClick, list_saved, save_on_click
from medici.network.schedule import cron_line, windows_command
from medici.network.verify import list_stale
from medici.store.db import connect, init_schema

KEY = b"test-only-suppression-key-32-bytes-min!!"
PEOPLE = {
    "Marisol Quenby": "https://brightloom.example.test/team",
    "Tobias Wrenfield": "https://www.brightloom.example.test/engineers",
    "Ines Quarrie": "https://quillfeather.example.test/people",
}


@pytest.fixture
def database(tmp_path):
    """Three people saved ten days ago, one of whom has nothing to do with the others' site."""
    path = tmp_path / "medici.db"
    then = datetime.now(UTC) - timedelta(days=10)
    with closing(connect(path)) as conn:
        init_schema(conn)
        for name, url in PEOPLE.items():
            person = ListingPerson(
                id=1,
                name=name,
                role_text="Engineer",
                label="team",
                confidence="high",
                source_url=url,
                excerpt=f"{name}, Engineer",
                company_confirmed=True,
                email=None,
                email_alternate=None,
                email_sources=(),
                no_guess_reason="No published addresses.",
            )
            save_on_click(conn, SaveClick(LOCAL_OWNER, "Brightloom", person, then), key=KEY)
    return path


class Web:
    """Invented sites. ``built`` is each site a fetcher was made for; ``read`` each page asked."""

    def __init__(self, pages: dict[str, str]) -> None:
        self.pages, self.built, self.read = pages, [], []

    def fetcher(self, domain: str):
        self.built.append(domain)
        if domain == "quillfeather.example.test":
            raise NotAllowed("refused")
        web = self

        class Site:
            def get(self, url: str) -> Page:
                web.read.append(url)
                return Page(markdown=web.pages[url], url=url, fetched_at=0.0)

        return Site()


def test_it_rechecks_saved_people_and_reports_counts_only(database, capsys):
    web = Web(
        {
            PEOPLE["Marisol Quenby"]: "Marisol Quenby, Engineer",
            PEOPLE["Tobias Wrenfield"]: "Nobody you know",
        }
    )
    assert main(["--db", str(database)], fetcher_for=web.fetcher) == 0
    out = capsys.readouterr().out
    assert "3 saved people checked" in out
    assert "1 still named on their page" in out
    assert "1 page gone or no longer naming them" in out
    assert "1 page could not be read" in out
    for name in PEOPLE:
        assert name.split()[1] not in out  # a scheduler may keep this output
    with closing(connect(database)) as conn:
        stale = [row.name for row in list_stale(conn, owner_id=LOCAL_OWNER)]
        fresh = list_saved(conn, owner_id=LOCAL_OWNER)[0]
    assert stale == ["Tobias Wrenfield"]
    assert datetime.now(UTC) - fresh.last_verified_at < timedelta(minutes=1)


def test_one_site_shares_one_fetcher_so_its_rate_limit_holds(database):
    web = Web({url: "" for url in PEOPLE.values()})
    main(["--db", str(database)], fetcher_for=web.fetcher)
    assert web.built == ["brightloom.example.test", "quillfeather.example.test"]


def test_by_default_only_the_shared_company_check_builds_fetchers():
    """An address, a local name or LinkedIn is refused before any request."""
    from medici.fetch import company_fetcher

    assert main.__kwdefaults__["fetcher_for"] is company_fetcher


def test_nobody_past_180_days_is_kept(database, capsys):
    with closing(connect(database)) as conn:
        old = (datetime.now(UTC) - timedelta(days=181)).isoformat()
        conn.execute("UPDATE contacts SET last_verified_at = ? WHERE name LIKE 'Ines%'", (old,))
        conn.commit()
    web = Web({url: "" for url in PEOPLE.values()})
    main(["--db", str(database)], fetcher_for=web.fetcher)
    assert "1 deleted" in capsys.readouterr().out
    assert web.built == ["brightloom.example.test"]


def test_an_empty_list_reads_nothing(tmp_path, capsys):
    path = tmp_path / "medici.db"
    with closing(connect(path)) as conn:
        init_schema(conn)
    web = Web({})
    assert main(["--db", str(path)], fetcher_for=web.fetcher) == 0
    assert "Nobody is saved" in capsys.readouterr().out
    assert web.built == []


def test_a_wrong_path_is_said_and_makes_no_database(tmp_path, capsys):
    path = tmp_path / "typo.db"
    assert main(["--db", str(path)], fetcher_for=Web({}).fetcher) == 1
    assert "no Medici database" in capsys.readouterr().err
    assert not path.exists()


@pytest.mark.integration
def test_printing_the_schedule_changes_nothing(tmp_path):
    done = subprocess.run(
        [sys.executable, "-m", "medici.network", "--schedule", "--db", str(tmp_path / "m.db")],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    assert "Nothing has been scheduled" in done.stdout
    assert "schtasks /Create" in done.stdout and "crontab -e" in done.stdout
    assert list(tmp_path.iterdir()) == []


def test_the_windows_task_runs_weekly_and_survives_spaces():
    command = windows_command(
        PureWindowsPath(r"C:\Program Files\Python\python.exe"), PureWindowsPath(r"D:\my data\m.db")
    )
    assert "/SC WEEKLY /D MON" in command
    assert (
        r'/TR "\"C:\Program Files\Python\python.exe\" -m medici.network --db \"D:\my data\m.db\""'
        in command
    )


def test_the_cron_line_runs_weekly_and_escapes_percent():
    line = cron_line(PurePosixPath("/usr/bin/python3"), PurePosixPath("/home/a b/50%/m.db"))
    schedule, command = line[:10], line[11:]
    assert schedule == "30 7 * * 1"
    assert shlex.split(command.replace(r"\%", "%")) == [
        "/usr/bin/python3",
        "-m",
        "medici.network",
        "--db",
        "/home/a b/50%/m.db",
    ]
