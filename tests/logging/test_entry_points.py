"""E14-3: what ``python -m medici.api`` and ``python -m medici.refresh`` log is masked.

These run the real commands. Only the listing repositories are replaced, by stand-ins planted
before the command starts, so nothing reaches the web. One stand-in logs as a library would.
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import textwrap
import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest

from medici.agent.__main__ import main as agent
from medici.batch.__main__ import main as batch
from medici.listings.models import ListingPerson, RawListing
from medici.listings.store import add_listings, init_listings, list_live, save_people
from medici.logging.safe import RedactingFilter
from medici.network.__main__ import main as network
from medici.store.db import connect, init_schema

pytestmark = [pytest.mark.integration, pytest.mark.privacy]

SRC = Path(__file__).resolve().parents[2] / "src"
NAME = "Marisol Quenby"
ADDRESS = "marisol.quenby@brightloom.example.test"
PERSONAL = re.compile(r"marisol|quenby|brightloom", re.IGNORECASE)

# Python imports ``sitecustomize`` by itself before the command's own first line.
NOISY_SOURCES = f"""
import logging

def fetch_simplify(get_text, *, now):
    log = logging.getLogger("thirdparty.feed")
    log.warning("asked %s at %s", "{NAME}", "{ADDRESS}")
    try:
        raise ValueError("{NAME} <{ADDRESS}> was refused")
    except ValueError:
        log.exception("lookup failed")
    own = logging.getLogger("thirdparty.own")  # a library that sets up its own logging, late
    own.addHandler(logging.StreamHandler())
    own.propagate = False
    own.error("own handler: %s at %s", "{NAME}", "{ADDRESS}")
    log.warning("badly formed %d", "{NAME} {ADDRESS}")
    log.warning("source finished")
    return []

import medici.sources.lists as lists
lists.fetch_simplify = fetch_simplify
lists.fetch_canadian = lambda get_text, *, now: []
lists.simplify_links = lambda get_text, *, now: {{}}
lists.canadian_links = lambda get_text: {{}}
"""

# Reading the arguments is the first thing either command does.
NOISY_ARGUMENTS = f"""
import argparse, logging

read_arguments = argparse.ArgumentParser.__init__

def noisy(self, *args, **kwargs):
    logging.getLogger("thirdparty").warning("starting for %s", "{ADDRESS}")
    read_arguments(self, *args, **kwargs)

argparse.ArgumentParser.__init__ = noisy
"""


@pytest.fixture
def database(tmp_path) -> Path:
    """A database that already holds one person."""
    path = tmp_path / "medici.db"
    now = datetime.now(UTC)
    conn = connect(path)
    init_schema(conn)
    init_listings(conn)
    url = "https://jobs.example.test/1"
    add_listings(conn, [RawListing("simplify", "Brightloom", "Intern", url, (), None)], now=now)
    person = ListingPerson(
        id=None,
        name=NAME,
        role_text="Engineer",
        label="team",
        confidence="high",
        source_url="https://brightloom.example.test/team",
        excerpt=f"{NAME}, Engineer",
        company_confirmed=True,
        email=None,
        email_alternate=None,
        email_sources=(),
        no_guess_reason="no examples",
    )
    save_people(conn, list_live(conn, now=now)[0].id, [person], now=now)
    conn.commit()
    conn.close()
    return path


def environment(tmp_path: Path, planted: str, database: Path) -> dict[str, str]:
    plants = tmp_path / "planted"
    plants.mkdir()
    (plants / "sitecustomize.py").write_text(textwrap.dedent(planted), encoding="utf-8")
    path = os.pathsep.join([str(plants), str(SRC)])
    return {**os.environ, "PYTHONPATH": path, "MEDICI_DB": str(database), "PYTHONUTF8": "1"}


def check_masked(err: str) -> None:
    assert "asked [name] at [email]" in err
    assert "Traceback" in err and "ValueError: [name] <[email]> was refused" in err
    assert "own handler: [name] at [email]" in err
    assert "source finished" in err  # a badly formed record did not stop the work
    assert PERSONAL.findall(err) == []


def test_the_refresh_masks_what_it_logs_and_prints_as_before(tmp_path, database):
    done = subprocess.run(
        [sys.executable, "-m", "medici.refresh"],
        env=environment(tmp_path, NOISY_SOURCES, database),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    check_masked(done.stderr)
    nothing = "0 added, 0 already here, 0 expired before, 0 over the limit"
    assert done.stdout.splitlines() == [
        "0 expired listings removed",
        f"simplify: {nothing}",
        f"canadian: {nothing}",
        "boards: failed (LookupError)",
        "postings: 0 descriptions added",
    ]


def test_the_server_masks_what_it_logs_and_prints_as_before(tmp_path, database):
    server = subprocess.Popen(
        [sys.executable, "-m", "medici.api", "--port", "0"],
        env=environment(tmp_path, NOISY_SOURCES, database),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    stop = threading.Timer(60, server.kill)  # a server that never logs must not hang the test
    stop.start()
    lines: list[str] = []
    try:
        opened = server.stdout.readline()
        for line in server.stderr:  # the missed refresh runs in the background
            lines.append(line)
            if "source finished" in line:
                break
    finally:
        stop.cancel()
        server.kill()
        server.communicate(timeout=10)
    check_masked("".join(lines))
    assert re.fullmatch(
        r"Medici is open at http://127\.0\.0\.1:\d+ \(Ctrl\+C stops it\)", opened.strip()
    )


@pytest.mark.parametrize(
    "command", ["medici.api", "medici.refresh", "medici.batch", "medici.agent", "medici.network"]
)
def test_the_mask_is_on_before_the_arguments_are_read(tmp_path, command):
    done = subprocess.run(
        [sys.executable, "-m", command, "--help"],
        env=environment(tmp_path, NOISY_ARGUMENTS, tmp_path / "medici.db"),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert done.returncode == 0
    assert done.stderr.splitlines() == ["starting for [email]"]


@pytest.mark.parametrize(
    ("main", "arguments"),
    [
        (batch, ["--budget", "1"]),
        (agent, ["Research listing 1", "--budget", "1"]),
        (network, ["--schedule"]),
    ],
    ids=["batch", "agent", "network"],
)
def test_each_command_masks_the_names_in_its_own_database(monkeypatch, database, main, arguments):
    for key in ("ANTHROPIC_API_KEY", "MEDICI_SUPPRESSION_KEY", "MEDICI_SUPPRESSION_KEY_FILE"):
        monkeypatch.delenv(key, raising=False)  # batch and agent stop before fetching anything
    mask = RedactingFilter()
    main([*arguments, "--db", str(database)], mask=mask)
    record = logging.LogRecord("x", logging.INFO, "", 0, "asked %s", (NAME,), None)
    mask.filter(record)
    assert record.getMessage() == "asked [name]"
