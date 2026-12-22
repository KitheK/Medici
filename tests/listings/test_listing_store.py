"""Adding, reading and expiring listings."""

from __future__ import annotations

import sqlite3
from datetime import timedelta

import pytest

from medici.listings.store import (
    AddReport,
    add_listings,
    get_draft,
    get_listing,
    init_listings,
    list_live,
    list_people,
    remove_expired,
    save_draft,
    save_people,
)
from medici.store.db import connect
from tests.listings.builders import DAY, NOW, add_one, person, raw, table_text

LIFE = 14 * DAY
TICK = timedelta(microseconds=1)


def boards(number, *, age_days=0.0, **changes):
    posted = NOW - timedelta(days=age_days)
    return raw(number, **({"source": "boards", "posted_at": posted} | changes))


def test_a_listing_reads_back_as_it_was_added(conn):
    row = raw(company_domain="example.test", description="Build robots.")
    assert add_listings(conn, [row], now=NOW) == AddReport(1, 0, 0, 0)
    (listing,) = list_live(conn, now=NOW)
    assert listing.raw == row
    assert (listing.added_at, listing.expires_at) == (NOW, NOW + LIFE)
    assert get_listing(conn, listing.id, now=NOW) == listing


def test_unknown_listing_is_none(conn):
    assert get_listing(conn, 99, now=NOW) is None


def test_newest_postings_come_first_and_undated_last(conn):
    rows = [raw(1, posted_at=None), raw(2, posted_at=NOW - 3 * DAY), raw(3, posted_at=NOW)]
    add_listings(conn, rows, now=NOW)
    assert [item.raw.url[-1] for item in list_live(conn, now=NOW)] == ["3", "2", "1"]


def test_reads_hide_an_expired_listing_before_cleanup(conn):
    listing_id = add_one(conn)
    save_people(conn, listing_id, [person()], now=NOW)
    save_draft(conn, listing_id, "email", {"subject": "Hi"}, now=NOW)
    before, end = NOW + LIFE - TICK, NOW + LIFE
    assert get_listing(conn, listing_id, now=before)
    assert len(list_live(conn, now=before)) == len(list_people(conn, listing_id, now=before)) == 1
    assert get_draft(conn, listing_id, "email", now=before) == {"subject": "Hi"}
    assert get_listing(conn, listing_id, now=end) is None
    assert list_live(conn, now=end) == list_people(conn, listing_id, now=end) == []
    assert get_draft(conn, listing_id, "email", now=end) is None


def test_expired_listings_accept_no_new_research_or_drafts(conn):
    listing_id = add_one(conn)
    with pytest.raises(LookupError):
        save_people(conn, listing_id, [person()], now=NOW + LIFE)
    with pytest.raises(LookupError):
        save_draft(conn, listing_id, "email", {}, now=NOW + LIFE)


@pytest.mark.privacy
def test_removal_deletes_everything_linked_and_keeps_only_a_hash(conn):
    old = add_one(conn, 1)
    fresh = add_one(conn, 2, now=NOW + DAY, company="Sample Foods")
    for listing_id, name in ((old, "Pat Opt"), (fresh, "Sam Lee")):
        save_people(conn, listing_id, [person(name)], now=NOW + DAY)
        save_draft(conn, listing_id, "email", {"body": f"Hello {name}"}, now=NOW + DAY)
        save_draft(conn, listing_id, "resume", {"for": name}, now=NOW + DAY)
    assert remove_expired(conn, now=NOW + LIFE) == 1
    left = table_text(conn)
    for gone in ("Pat", "opt@", "Example Robotics", "jobs.example.test/robotics/1"):
        assert gone not in left
    assert len(list_people(conn, fresh, now=NOW + LIFE)) == 1
    assert get_draft(conn, fresh, "email", now=NOW + LIFE)


def test_the_same_posting_does_not_come_back(conn):
    add_one(conn)
    later = NOW + LIFE
    again = raw(url=raw().url + "?utm_source=x", source="canadian")
    # Once before cleanup has run, and once after.
    assert add_listings(conn, [again], now=later) == AddReport(0, 0, 1, 0)
    remove_expired(conn, now=later)
    assert add_listings(conn, [again], now=later) == AddReport(0, 0, 1, 0)
    assert list_live(conn, now=later) == []


def test_duplicates_across_sources_are_one_listing(conn):
    rows = [raw(), raw(source="boards", url=raw().url + "?gh_src=1"), raw(source="canadian")]
    assert add_listings(conn, rows, now=NOW) == AddReport(1, 2, 0, 0)
    assert add_listings(conn, rows, now=NOW + DAY) == AddReport(0, 3, 0, 0)
    (listing,) = list_live(conn, now=NOW + DAY)
    assert listing.expires_at == NOW + LIFE


def test_a_duplicate_fills_in_details_the_first_source_lacked(conn):
    add_listings(conn, [raw(posted_at=None)], now=NOW)
    fuller = raw(source="boards", company_domain="example.test", description="Build robots.")
    add_listings(conn, [fuller], now=NOW)
    add_listings(conn, [raw(description="Other text")], now=NOW)
    (listing,) = list_live(conn, now=NOW)
    assert listing.raw.source == "simplify"
    assert listing.raw.company_domain == "example.test"
    assert listing.raw.description == "Build robots."
    assert listing.raw.posted_at == NOW - DAY


def test_pasted_jobs_without_a_link_are_told_apart_by_their_text(conn):
    rows = [raw(url="", source="pasted", title=title) for title in ("One", "Two", "One")]
    assert add_listings(conn, rows, now=NOW) == AddReport(2, 1, 0, 0)


def test_board_limit_counts_live_rows_across_runs(conn):
    first = add_listings(conn, [boards(n, age_days=5) for n in range(150)], now=NOW)
    second = add_listings(conn, [boards(n, age_days=6) for n in range(150, 300)], now=NOW)
    assert (first.added, second.added, second.over_limit) == (150, 50, 100)
    assert len(list_live(conn, now=NOW)) == 200


def test_board_limit_keeps_the_newest_postings(conn):
    add_listings(conn, [boards(n, age_days=5) for n in range(199)], now=NOW)
    add_listings(conn, [boards(500, posted_at=None)], now=NOW)
    report = add_listings(conn, [boards(501, age_days=1), boards(502, age_days=9)], now=NOW)
    assert report == AddReport(1, 0, 0, 1)
    kept = {item.raw.url.rsplit("/", 1)[1] for item in list_live(conn, now=NOW)}
    assert len(kept) == 200 and "501" in kept and not kept & {"500", "502"}


def test_the_limit_never_removes_a_listing_the_user_has_worked_on(conn):
    listing_id = add_one(conn, 900, source="boards", posted_at=None)
    save_draft(conn, listing_id, "resume", {}, now=NOW)
    add_listings(conn, [boards(n) for n in range(250)], now=NOW)
    assert get_listing(conn, listing_id, now=NOW)
    assert len(list_live(conn, now=NOW)) == 200


def test_expired_board_rows_free_their_places(conn):
    add_listings(conn, [boards(n) for n in range(200)], now=NOW)
    later = NOW + LIFE
    report = add_listings(conn, [boards(n, posted_at=later) for n in range(200, 400)], now=later)
    assert report.added == 200


def test_other_sources_are_not_capped(conn):
    rows = [raw(n, source=("simplify", "canadian")[n % 2]) for n in range(450)]
    assert add_listings(conn, rows, now=NOW).added == 450


def test_a_board_listing_also_in_a_repository_leaves_the_limit(conn):
    add_listings(conn, [boards(n) for n in range(200)], now=NOW)
    add_listings(conn, [raw(0, source="canadian")], now=NOW)
    assert add_listings(conn, [boards(777)], now=NOW).added == 1
    assert len(list_live(conn, now=NOW)) == 201


def test_a_listing_left_out_by_the_limit_can_still_come_from_a_repository(conn):
    add_listings(conn, [boards(n) for n in range(200)] + [boards(300, age_days=8)], now=NOW)
    assert add_listings(conn, [raw(300)], now=NOW).added == 1


def test_a_bad_row_adds_nothing(conn):
    with pytest.raises(sqlite3.IntegrityError):
        add_listings(conn, [raw(1), raw(2, source="elsewhere")], now=NOW)
    assert list_live(conn, now=NOW) == []


def test_changes_join_a_transaction_the_caller_already_opened(conn):
    """So an opt-out and the deletion it causes can succeed or fail together."""
    conn.execute("BEGIN")
    add_listings(conn, [raw()], now=NOW)
    conn.rollback()
    assert list_live(conn, now=NOW) == []


def test_listings_are_kept_on_disk_and_init_is_repeatable(tmp_path):
    path = tmp_path / "medici.db"
    for expected in (0, 1):
        conn = connect(path)
        init_listings(conn)
        assert len(list_live(conn, now=NOW)) == expected
        add_listings(conn, [raw()], now=NOW)
        conn.close()
