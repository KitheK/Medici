import sqlite3

import board_feeds as feeds
import pytest

from medici.fetch.ratelimit import RateLimiter
from medici.sources.boards import (
    BoardCompany,
    BoardSchedule,
    BoardsUnavailable,
    fetch_boards,
    settings,
)

COMPANIES = [BoardCompany("ashby", f"c{n}") for n in range(5)]


@pytest.fixture
def conn():
    with sqlite3.connect(":memory:") as connection:
        yield connection


def slugs(companies):
    return [company.slug for company in companies]


def fetch(companies, schedule, *, now=feeds.NOW, fails=(), **options):
    """One refresh; returns the slugs it asked for."""
    asked = []

    def get_text(url):
        slug = url.rsplit("/", 1)[1]
        asked.append(slug)
        if slug in fails:
            raise OSError("HTTP 404")
        return feeds.ashby(feeds.ashby_job(slug))

    limiter = RateLimiter(clock=lambda: 0.0, sleep=lambda seconds: None)
    fetch_boards(get_text, companies, now=now, limiter=limiter, schedule=schedule, **options)
    return asked


def test_a_long_list_is_spread_over_refreshes_and_starts_again(conn):
    schedule = BoardSchedule(conn)
    runs = [fetch(COMPANIES, schedule, now=feeds.ago(10 - day), batch=2) for day in range(4)]
    assert runs == [["c0", "c1"], ["c2", "c3"], ["c4", "c0"], ["c1", "c2"]]


def test_the_position_survives_a_restart(tmp_path):
    path = tmp_path / "boards.db"
    for day, expected in ((1, ["c0", "c1"]), (0, ["c2", "c3"])):
        connection = sqlite3.connect(path)
        assert fetch(COMPANIES, BoardSchedule(connection), now=feeds.ago(day), batch=2) == expected
        connection.close()


def test_a_dead_board_waits_its_turn_like_the_others(conn):
    schedule = BoardSchedule(conn)
    assert fetch(COMPANIES, schedule, now=feeds.ago(1), batch=2, fails={"c0"}) == ["c0", "c1"]
    assert fetch(COMPANIES, schedule, batch=2) == ["c2", "c3"]


def test_a_run_with_no_network_does_not_use_up_a_turn(conn):
    schedule = BoardSchedule(conn)
    with pytest.raises(BoardsUnavailable):
        fetch(COMPANIES, schedule, batch=2, fails={"c0", "c1"})
    assert fetch(COMPANIES, schedule, batch=2) == ["c0", "c1"]


def test_an_interrupted_run_reads_the_same_boards_again(conn):
    schedule = BoardSchedule(conn)

    def stop(done, total):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        fetch(COMPANIES, schedule, batch=2, on_progress=stop)
    assert fetch(COMPANIES, schedule, batch=2) == ["c0", "c1"]


def test_a_newly_found_company_goes_first(conn):
    schedule = BoardSchedule(conn)
    fetch(COMPANIES, schedule, now=feeds.ago(1), batch=5)
    new = BoardCompany("ashby", "new")
    assert slugs(schedule.next_batch([*COMPANIES, new], 2)) == ["new", "c0"]


def test_the_same_slug_on_two_boards_is_two_companies(conn):
    schedule = BoardSchedule(conn)
    schedule.mark_read([BoardCompany("ashby", "Maple")], feeds.NOW)
    lever = BoardCompany("lever", "maple")
    assert schedule.next_batch([BoardCompany("ashby", "maple"), lever], 1) == [lever]


def test_one_refresh_is_enough_for_every_board_behind_the_lists():
    """There were 1,058 on 2026-12-30."""
    assert settings.BATCH > 1_058


def test_without_a_schedule_every_company_is_read():
    assert len(fetch(COMPANIES, None, batch=2)) == 5


def test_progress_is_reported_for_failures_too(conn):
    seen = []
    fetch(
        COMPANIES,
        BoardSchedule(conn),
        batch=3,
        fails={"c1"},
        on_progress=lambda done, total: seen.append((done, total)),
    )
    assert seen == [(1, 3), (2, 3), (3, 3)]
