"""E12-4: an opt-out, however it arrives, removes the person from every live listing at once.

All names, companies and addresses are invented.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from medici.listings.models import ListingPerson, RawListing
from medici.listings.store import add_listings, init_listings, list_live, list_people, save_people
from medici.optout.routes import handle_opt_out, parse_opt_out_body
from medici.optout.service import PersonKey, is_person_suppressed, opt_out, opt_out_person
from medici.store.db import connect, init_schema

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
KEY = b"test-only-suppression-key-32-bytes-min!!"
COMPANY = "Brightloom Analytics"
DOMAIN = "brightloom.example.test"


def _listing(number: int, company: str = COMPANY) -> RawListing:
    return RawListing(
        source="simplify",
        company=company,
        title=f"Data intern {number}",
        url=f"https://jobs.example.test/{number}",
        locations=("Toronto, ON",),
        posted_at=NOW - timedelta(days=1),
    )


def _person(name: str, label: str = "recruiter", email: str | None = None) -> ListingPerson:
    return ListingPerson(
        id=None,
        name=name,
        role_text="Talent partner" if label == "recruiter" else "Data engineer",
        label=label,
        confidence="medium",
        source_url="https://profiles.example.test/in/someone",
        excerpt=f"{name}, at work",
        company_confirmed=False,
        email=email,
        email_alternate=None,
        email_sources=(),
        no_guess_reason=None if email else "No published addresses.",
    )


@pytest.fixture
def conn():
    connection = connect(":memory:")
    init_schema(connection)
    init_listings(connection)
    yield connection
    connection.close()


@pytest.fixture
def listings(conn):
    add_listings(conn, [_listing(1), _listing(2), _listing(3, "Elsewhere Co")], now=NOW)
    by_company = {}
    for live in list_live(conn, now=NOW):
        by_company.setdefault(live.raw.company, []).append(live.id)
    ours, theirs = by_company[COMPANY], by_company["Elsewhere Co"]
    marisol = _person("Marisol Fennimore", email=f"marisol.fennimore@{DOMAIN}")
    team = _person("Ines Okonjo", "team")
    for listing_id in ours:
        save_people(conn, listing_id, [marisol, team], now=NOW)
    save_people(conn, theirs[0], [_person("Marisol Fennimore")], now=NOW)  # a namesake
    return ours, theirs


def _names(conn, listing_id):
    return {p.name for p in list_people(conn, listing_id, now=NOW)}


def test_the_opt_out_page_removes_the_person_from_every_live_listing_at_once(conn, listings):
    ours, theirs = listings
    request = parse_opt_out_body(
        b'{"identifier": "Marisol Fennimore", "company": "Brightloom Analytics"}'
    )
    assert handle_opt_out(conn, request, key=KEY).status_code == 204

    for listing_id in ours:
        assert _names(conn, listing_id) == {"Ines Okonjo"}
    assert _names(conn, theirs[0]) == {"Marisol Fennimore"}  # another company's namesake stays
    assert is_person_suppressed(conn, PersonKey(name="Marisol Fennimore", company=COMPANY), key=KEY)


def test_an_address_alone_removes_every_entry_saved_with_it(conn, listings):
    ours, _theirs = listings
    opt_out(conn, f"marisol.fennimore@{DOMAIN}", key=KEY)
    for listing_id in ours:
        assert "Marisol Fennimore" not in _names(conn, listing_id)
    stored = conn.execute("SELECT email FROM listing_people").fetchall()
    assert all(row[0] != f"marisol.fennimore@{DOMAIN}" for row in stored)


def test_opting_out_a_person_by_key_reaches_listings_too(conn, listings):
    ours, _theirs = listings
    opt_out_person(conn, PersonKey(name="Ines Okonjo", company=COMPANY), key=KEY)
    for listing_id in ours:
        assert _names(conn, listing_id) == {"Marisol Fennimore"}


def test_a_name_without_a_company_removes_nobody(conn, listings):
    ours, theirs = listings
    with pytest.raises(ValueError):
        opt_out_person(conn, PersonKey(name="Marisol Fennimore"), key=KEY)
    for listing_id in ours:
        assert "Marisol Fennimore" in _names(conn, listing_id)
    assert "Marisol Fennimore" in _names(conn, theirs[0])


def test_a_database_without_listings_still_records_the_opt_out():
    connection = connect(":memory:")
    init_schema(connection)
    opt_out(connection, "Marisol Fennimore", company=COMPANY, key=KEY)
    who = PersonKey(name="Marisol Fennimore", company=COMPANY)
    assert is_person_suppressed(connection, who, key=KEY)
    connection.close()


def test_if_recording_the_opt_out_fails_the_listings_are_left_as_they_were(
    conn, listings, monkeypatch
):
    from medici.optout import service

    def broken(*_args, **_kwargs):
        raise RuntimeError("disk full")

    ours, _theirs = listings
    monkeypatch.setattr(service.contacts, "suppress_and_delete", broken)
    with pytest.raises(RuntimeError):
        opt_out(conn, "Marisol Fennimore", company=COMPANY, key=KEY)
    for listing_id in ours:
        assert _names(conn, listing_id) == {"Marisol Fennimore", "Ines Okonjo"}
    assert not conn.in_transaction
