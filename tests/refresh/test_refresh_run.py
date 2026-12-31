"""One run: remove what expired, then load every source. Sources are fakes."""

from __future__ import annotations

import logging
import subprocess
import sys
from datetime import UTC, datetime, timedelta

import pytest

from medici.listings.models import RawListing
from medici.listings.store import add_listings, init_listings, list_live
from medici.optout.service import opt_out_person
from medici.refresh.run import RefreshRunning, needs_refresh, refresh, refresh_if_due
from medici.store.db import connect, init_schema
from medici.store.identity import PersonKey

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
DAY = timedelta(days=1)


def raw(number, source="simplify"):
    url = f"https://jobs.example.test/{number}"
    return RawListing(source, "Example Robotics", "Intern", url, ("Toronto, ON",), NOW)


def broken():
    raise OSError("could not reach pat.opt@example.test")


@pytest.fixture
def path(tmp_path):
    return tmp_path / "medici.db"


@pytest.fixture
def conn(path):
    connection = connect(path)
    yield connection
    connection.close()


def test_expired_listings_go_before_new_ones_are_added(conn):
    init_listings(conn)
    add_listings(conn, [raw(1)], now=NOW - 14 * DAY)
    seen = []

    def source():
        seen.append(conn.execute("SELECT count(*) FROM listings").fetchone()[0])
        return [raw(1), raw(2), raw(2)]

    report = refresh(conn, {"simplify": source}, now=NOW)
    assert seen == [0]
    assert report.removed == 1
    (result,) = report.sources
    assert (result.name, result.added, result.duplicate, result.already_expired) == (
        "simplify",
        1,
        1,
        1,
    )
    assert [item.raw.url for item in list_live(conn, now=NOW)] == [raw(2).url]


def test_one_failing_source_is_reported_and_the_rest_load(conn):
    sources = {
        "simplify": broken,
        "canadian": lambda: [raw(1, "elsewhere")],
        "boards": lambda: [raw(2, "boards")],
    }
    report = refresh(conn, sources, now=NOW)
    assert [s.error for s in report.sources] == ["OSError", "IntegrityError", None]
    assert report.loaded
    assert [item.raw.url for item in list_live(conn, now=NOW)] == [raw(2).url]


@pytest.mark.privacy
def test_error_text_which_can_hold_anything_is_not_repeated(conn, caplog):
    caplog.set_level(logging.DEBUG)
    report = refresh(conn, {"simplify": broken}, now=NOW)
    assert "pat" not in (repr(report) + caplog.text).lower()


def test_two_runs_cannot_overlap(conn, path):
    other = connect(path)

    def source():
        with pytest.raises(RefreshRunning):
            refresh(other, {}, now=NOW)
        return [raw(1)]

    assert refresh(conn, {"simplify": source}, now=NOW).sources[0].added == 1
    assert refresh(other, {"simplify": lambda: [raw(2)]}, now=NOW).sources[0].added == 1
    other.close()


def test_the_app_can_write_while_a_run_is_fetching(conn, path):
    app = connect(path)

    def source():
        add_listings(app, [raw(7, "pasted")], now=NOW)
        return []

    assert refresh(conn, {"simplify": source}, now=NOW).sources[0].error is None
    app.close()


def test_an_interrupted_run_does_not_block_the_next(conn):
    def interrupted():
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        refresh(conn, {"simplify": interrupted}, now=NOW)
    assert needs_refresh(conn, NOW)
    assert refresh(conn, {"simplify": lambda: [raw(1)]}, now=NOW).loaded


@pytest.mark.integration
def test_a_run_that_was_killed_does_not_block_the_next(conn, path):
    code = (
        "import os, sys; from datetime import datetime, UTC\n"
        "from medici.refresh.run import refresh; from medici.store.db import connect\n"
        "refresh(connect(sys.argv[1]), {'simplify': lambda: os._exit(9)}, now=datetime.now(UTC))"
    )
    killed = subprocess.run([sys.executable, "-c", code, str(path)], timeout=60)
    assert killed.returncode == 9
    assert refresh(conn, {"simplify": lambda: [raw(1)]}, now=NOW).loaded


def test_a_missed_run_is_due_at_the_next_start(conn):
    assert needs_refresh(conn, NOW)
    refresh(conn, {"simplify": lambda: []}, now=NOW)
    assert not needs_refresh(conn, NOW)
    assert not needs_refresh(conn, NOW + DAY)
    assert needs_refresh(conn, NOW + DAY + timedelta(seconds=1))
    assert needs_refresh(conn, NOW + 5 * DAY)


def test_a_start_up_run_happens_only_when_one_was_missed(conn):
    calls = []

    def source():
        calls.append(1)
        return [raw(len(calls))]

    assert refresh_if_due(conn, {"simplify": source}, now=NOW).loaded
    assert refresh_if_due(conn, {"simplify": source}, now=NOW + DAY) is None
    assert refresh_if_due(conn, {"simplify": source}, now=NOW + 2 * DAY).loaded
    assert len(calls) == 2


def test_the_app_and_the_start_up_task_never_both_make_up_a_run(conn, path):
    """Whichever starts second is refused while the first runs, and finds nothing due after."""
    other = connect(path)

    def source():
        with pytest.raises(RefreshRunning):
            refresh_if_due(other, {}, now=NOW)
        return [raw(1)]

    assert refresh_if_due(conn, {"simplify": source}, now=NOW).loaded
    assert refresh_if_due(other, {"simplify": source}, now=NOW) is None
    other.close()


def test_a_run_dated_in_the_future_does_not_stop_refreshes(conn):
    """The computer's clock was wrong, then corrected."""
    refresh(conn, {"simplify": lambda: []}, now=NOW + 300 * DAY)
    assert needs_refresh(conn, NOW)


def test_a_run_where_nothing_loaded_does_not_count(conn):
    refresh(conn, {"simplify": lambda: []}, now=NOW)
    later = NOW + 2 * DAY
    assert not refresh(conn, {"simplify": broken, "canadian": broken}, now=later).loaded
    assert needs_refresh(conn, later)
    refresh(conn, {"simplify": broken, "canadian": lambda: []}, now=later)
    assert not needs_refresh(conn, later)


def test_works_on_an_in_memory_database():
    conn = connect(":memory:")
    assert refresh(conn, {"simplify": lambda: [raw(1)]}, now=NOW).loaded
    conn.close()


@pytest.mark.privacy
def test_a_refresh_checks_the_descriptions_that_are_already_here(conn, monkeypatch):
    monkeypatch.setenv("MEDICI_SUPPRESSION_KEY", "invented-opt-out-key-of-32-bytes-or-more")
    refresh(conn, {"simplify": lambda: [raw(1)]}, now=NOW)
    init_schema(conn)
    company = list_live(conn, now=NOW)[0].raw.company
    opt_out_person(conn, PersonKey(name="Wren Tallow", company=company))
    conn.execute("UPDATE listings SET description = 'Ask Wren Tallow.'")
    conn.commit()
    refresh(conn, {"simplify": list}, now=NOW)
    assert [row[0] for row in conn.execute("SELECT description FROM listings")] == [""]
