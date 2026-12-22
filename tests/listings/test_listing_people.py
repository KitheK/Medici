"""People, email guesses, drafts and the user's facts."""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from medici.listings.store import (
    add_listings,
    forget_person,
    get_draft,
    get_facts,
    get_listing,
    init_listings,
    list_people,
    remove_expired,
    save_draft,
    save_facts,
    save_people,
    set_guess_status,
)
from medici.resume.schema import EmployerFact, ProjectFact, SchoolFact, UserFacts
from medici.store.identity import PersonKey
from tests.listings.builders import DAY, NOW, add_one, person, raw, table_text

Key = PersonKey


def names(conn, listing_id):
    return [p.name for p in list_people(conn, listing_id, now=NOW)]


def only(conn, listing_id):
    (found,) = list_people(conn, listing_id, now=NOW)
    return found


def mark(conn, listing_id, status):
    return set_guess_status(conn, only(conn, listing_id).id, status, now=NOW)


def test_people_read_back_as_saved_with_an_id(conn):
    listing_id = add_one(conn)
    people = [person("Ada Sample", label="recruiter"), person("Pat Opt", email_alternate=None)]
    save_people(conn, listing_id, people, now=NOW)
    found = list_people(conn, listing_id, now=NOW)
    assert all(p.id for p in found)
    assert [replace(p, id=None) for p in found] == people


def test_new_research_replaces_unconfirmed_people(conn):
    listing_id = add_one(conn)
    save_people(conn, listing_id, [person("Ada Sample")], now=NOW)
    save_people(conn, listing_id, [person("Pat Opt")], now=NOW)
    assert names(conn, listing_id) == ["Pat Opt"]


def test_only_the_user_can_confirm_a_guess(conn):
    listing_id = add_one(conn)
    save_people(conn, listing_id, [person(guess_status="confirmed")], now=NOW)
    assert only(conn, listing_id).guess_status == "unconfirmed"


def test_a_confirmed_guess_survives_new_research(conn):
    listing_id = add_one(conn)
    save_people(conn, listing_id, [person("Pat Opt"), person("Ada Sample")], now=NOW)
    target = list_people(conn, listing_id, now=NOW)[0]
    confirmed = set_guess_status(conn, target.id, "confirmed", now=NOW)
    assert confirmed.guess_status == "confirmed"
    again = replace(person("Pat Opt"), name="PAT  Ópt", email="new@example.test")
    save_people(conn, listing_id, [again, person("Sam Lee")], now=NOW)
    assert confirmed in list_people(conn, listing_id, now=NOW)
    assert names(conn, listing_id) == ["Pat Opt", "Sam Lee"]
    save_people(conn, listing_id, [], now=NOW)
    assert list_people(conn, listing_id, now=NOW) == [confirmed]


def test_a_confirmed_guess_goes_with_its_listing(conn):
    listing_id = add_one(conn)
    save_people(conn, listing_id, [person()], now=NOW)
    mark(conn, listing_id, "confirmed")
    remove_expired(conn, now=NOW + 14 * DAY)
    assert conn.execute("SELECT count(*) FROM listing_people").fetchone()[0] == 0


def test_a_listing_never_shows_more_than_one_recruiter_and_two_team_members(conn):
    listing_id = add_one(conn)
    save_people(conn, listing_id, [person("Pat Opt", label="recruiter")], now=NOW)
    mark(conn, listing_id, "confirmed")
    new = [person("Ada Sample", label="recruiter")]
    new += [person(n) for n in ("Sam Lee", "Kim Roe", "Lou Doe")]
    save_people(conn, listing_id, new, now=NOW)
    assert names(conn, listing_id) == ["Pat Opt", "Sam Lee", "Kim Roe"]


def test_a_wrong_guess_switches_to_the_alternate(conn):
    listing_id = add_one(conn)
    save_people(conn, listing_id, [person()], now=NOW)
    updated = mark(conn, listing_id, "wrong")
    assert (updated.email, updated.email_alternate) == ("popt@example.test", None)
    assert updated.guess_status == "unconfirmed"
    assert only(conn, listing_id) == updated


def test_when_both_guesses_are_wrong_there_is_no_guess(conn):
    listing_id = add_one(conn)
    save_people(conn, listing_id, [person()], now=NOW)
    mark(conn, listing_id, "wrong")
    updated = mark(conn, listing_id, "wrong")
    assert (updated.email, updated.guess_status) == (None, "wrong")
    assert updated.no_guess_reason
    assert mark(conn, listing_id, "wrong") == updated


def test_a_wrong_address_is_never_offered_again_for_that_listing(conn):
    listing_id = add_one(conn)
    save_people(conn, listing_id, [person()], now=NOW)
    mark(conn, listing_id, "wrong")
    save_people(conn, listing_id, [person(email="Pat.Opt@Example.test")], now=NOW)
    assert only(conn, listing_id).email == "popt@example.test"
    swapped = person(email="popt@example.test", email_alternate="pat.opt@example.test")
    save_people(conn, listing_id, [swapped], now=NOW)
    assert only(conn, listing_id).email_alternate is None
    mark(conn, listing_id, "wrong")
    save_people(conn, listing_id, [person()], now=NOW)
    assert only(conn, listing_id).email is None
    assert only(conn, listing_id).guess_status == "wrong"


def test_a_wrong_address_is_withdrawn_from_others_on_the_listing(conn):
    listing_id = add_one(conn)
    shared = "team@example.test"
    save_people(
        conn,
        listing_id,
        [person("Pat Opt", email=shared), person("Sam Lee", email_alternate=shared)],
        now=NOW,
    )
    pat, _ = list_people(conn, listing_id, now=NOW)
    set_guess_status(conn, pat.id, "wrong", now=NOW)
    assert [p.email_alternate for p in list_people(conn, listing_id, now=NOW)] == [None, None]


def test_a_wrong_address_still_counts_on_other_listings(conn):
    first, second = add_one(conn, 1), add_one(conn, 2)
    for listing_id in (first, second):
        save_people(conn, listing_id, [person()], now=NOW)
    mark(conn, first, "wrong")
    assert only(conn, second).email == "pat.opt@example.test"


def test_a_confirmation_can_be_undone_or_changed_to_wrong(conn):
    listing_id = add_one(conn)
    save_people(conn, listing_id, [person()], now=NOW)
    mark(conn, listing_id, "confirmed")
    assert mark(conn, listing_id, "unconfirmed").guess_status == "unconfirmed"
    mark(conn, listing_id, "confirmed")
    assert mark(conn, listing_id, "wrong").email == "popt@example.test"


def test_bad_status_changes_are_refused(conn):
    listing_id = add_one(conn)
    no_guess = person(email=None, email_alternate=None, no_guess_reason="No examples")
    save_people(conn, listing_id, [no_guess], now=NOW)
    for status in ("confirmed", "wrong", "maybe"):
        with pytest.raises(ValueError):
            mark(conn, listing_id, status)
    person_id = only(conn, listing_id).id
    with pytest.raises(LookupError):
        set_guess_status(conn, person_id + 1, "confirmed", now=NOW)
    with pytest.raises(LookupError):
        set_guess_status(conn, person_id, "confirmed", now=NOW + 14 * DAY)


def test_drafts_are_kept_per_kind_and_replaced_on_save(conn):
    listing_id = add_one(conn)
    save_draft(conn, listing_id, "email", {"subject": "One"}, now=NOW)
    save_draft(conn, listing_id, "email", {"subject": "Café"}, now=NOW)
    save_draft(conn, listing_id, "resume", {"tools": ["Python"]}, now=NOW)
    assert get_draft(conn, listing_id, "email", now=NOW) == {"subject": "Café"}
    assert get_draft(conn, listing_id, "resume", now=NOW) == {"tools": ["Python"]}
    with pytest.raises(ValueError):
        save_draft(conn, listing_id, "letter", {}, now=NOW)


def test_the_clock_is_used_when_no_time_is_given(conn):
    listing_id = add_one(conn, now=datetime.now(UTC))
    save_draft(conn, listing_id, "email", {"subject": "Hi"})
    assert get_draft(conn, listing_id, "email") == {"subject": "Hi"}
    expired = add_one(conn, 2, now=datetime.now(UTC) - 20 * DAY)
    with pytest.raises(LookupError):
        save_draft(conn, expired, "email", {})


def test_facts_are_stored_apart_from_listings(conn):
    assert get_facts(conn) is None
    listing_id = add_one(conn)
    facts = UserFacts(
        employers=(EmployerFact("Sample Foods", title="Intern", bullets=("Built a tool",)),),
        schools=(SchoolFact("Example University"),),
        tools=("Python",),
        projects=(ProjectFact("Robot", tools=("C",)),),
    )
    save_facts(conn, UserFacts((), (), ()))
    save_facts(conn, facts)
    remove_expired(conn, now=NOW + 14 * DAY)
    assert get_listing(conn, listing_id, now=NOW) is None
    assert get_facts(conn) == facts


@pytest.mark.privacy
@pytest.mark.parametrize(
    "key",
    [
        Key("Pat Opt", "Example Robotics"),
        Key("  PÁT  opt", "example robotics, Inc."),
        Key(email="mailto:Pat.Opt@Example.test"),
        Key(email="popt@example.test"),
    ],
)
def test_forget_person_removes_them_from_every_listing(conn, key):
    ids = [add_one(conn, 1), add_one(conn, 2, company="Example Robotics Ltd.")]
    pat = person(source_url="https://robotics.example.test/people/pat")
    for listing_id in ids:
        save_people(conn, listing_id, [pat, person("Sam Lee")], now=NOW)
    set_guess_status(conn, list_people(conn, ids[0], now=NOW)[0].id, "confirmed", now=NOW)
    assert forget_person(conn, key) == 2
    assert [names(conn, i) for i in ids] == [["Sam Lee"], ["Sam Lee"]]


@pytest.mark.privacy
def test_a_page_where_they_were_found_is_not_their_profile(conn):
    """A team page lists colleagues too; only the person's own email or name singles them out."""
    listing_id = add_one(conn)
    team = "https://robotics.example.test/team"
    save_people(conn, listing_id, [person(source_url=team), person("Sam Lee")], now=NOW)
    assert forget_person(conn, Key(profile_url=team)) == 0
    assert names(conn, listing_id) == ["Pat Opt", "Sam Lee"]


def test_linked_rows_go_with_a_listing_on_any_connection():
    plain = sqlite3.connect(":memory:")
    plain.row_factory = sqlite3.Row
    init_listings(plain)
    listing_id = add_one(plain)
    save_people(plain, listing_id, [person()], now=NOW)
    remove_expired(plain, now=NOW + 14 * DAY)
    assert plain.execute("SELECT count(*) FROM listing_people").fetchone()[0] == 0


@pytest.mark.privacy
def test_an_email_also_finds_copies_saved_without_it(conn):
    first, second = add_one(conn, 1), add_one(conn, 2)
    save_people(conn, first, [person()], now=NOW)
    save_people(conn, second, [person(email=None, email_alternate=None)], now=NOW)
    assert forget_person(conn, Key(email="pat.opt@example.test")) == 2


@pytest.mark.privacy
def test_a_namesake_at_another_company_stays(conn):
    listing_id = add_one(conn, company="Sample Foods")
    save_people(conn, listing_id, [person(email=None, email_alternate=None)], now=NOW)
    assert forget_person(conn, Key("Pat Opt", "Example Robotics", "pat.opt@example.test")) == 0
    assert names(conn, listing_id) == ["Pat Opt"]


@pytest.mark.privacy
@pytest.mark.parametrize("key", [Key(), Key("Pat Opt"), Key(company="Example"), Key("  ", "X")])
def test_a_name_without_a_company_is_refused(conn, key):
    with pytest.raises(ValueError):
        forget_person(conn, key)


@pytest.mark.privacy
def test_forgetting_leaves_no_trace_in_guesses_drafts_or_descriptions(conn):
    text = "Questions? Write to Pat Opt."
    first = add_one(conn, 1, description=text)
    second = add_one(conn, 2)  # research moved on, but an old draft still names them
    save_people(conn, first, [person(), person("Sam Lee")], now=NOW)
    pat = list_people(conn, first, now=NOW)[0]
    set_guess_status(conn, pat.id, "wrong", now=NOW)
    save_draft(conn, first, "email", {"body": "Hi Pat,"}, now=NOW)
    save_draft(conn, second, "email", {"body": "Dear Pat Opt,"}, now=NOW)
    save_draft(conn, first, "resume", {"tools": ["Python"]}, now=NOW)
    forget_person(conn, Key("Pat Opt", "Example Robotics"))
    add_listings(conn, [raw(1, description=text)], now=NOW)  # the next daily run
    left = table_text(conn)
    assert "Pat" not in left and "opt@" not in left
    assert get_draft(conn, first, "resume", now=NOW)
    assert names(conn, first) == ["Sam Lee"]


@pytest.mark.privacy
def test_an_unrelated_draft_is_kept(conn):
    listing_id = add_one(conn, company="Sample Foods")
    save_draft(conn, listing_id, "email", {"body": "Hi Sam,"}, now=NOW)
    forget_person(conn, Key("Pat Opt", "Example Robotics"))
    assert get_draft(conn, listing_id, "email", now=NOW)


@pytest.mark.privacy
def test_nothing_personal_is_logged(conn, caplog):
    caplog.set_level(logging.DEBUG)
    listing_id = add_one(conn)
    save_people(conn, listing_id, [person()], now=NOW)
    mark(conn, listing_id, "wrong")
    forget_person(conn, Key("Pat Opt", "Example Robotics"))
    with pytest.raises(LookupError) as error:
        set_guess_status(conn, 1, "confirmed", now=NOW)
    assert "pat" not in (caplog.text + str(error.value)).lower()
