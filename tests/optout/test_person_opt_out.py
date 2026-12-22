"""One person's opt-out: every identifier, every owner, saved or not, and no one else."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from medici.optout.routes import handle_opt_out, parse_opt_out_body
from medici.optout.service import (
    OutputPerson,
    PersonKey,
    exclude_suppressed,
    is_person_suppressed,
    opt_out,
    opt_out_person,
)
from medici.store import suppression
from medici.store.contacts import SuppressedContactError, save_contact
from medici.store.db import connect, init_schema

pytestmark = pytest.mark.privacy

NOW = datetime(2026, 1, 15, 12, 0, 0, tzinfo=UTC)
NAME = "Pat Opt"
COMPANY = "Example Robotics"
EMAIL = "pat.opt@example.test"
URL = "https://example.test/people/pat-opt"
BY_PERSON = PersonKey(name=NAME, company=COMPANY)


def save(conn, **changes) -> int:
    fields = {
        "name": NAME,
        "company": COMPANY,
        "owner_id": "owner-a",
        "role_text": "Engineer",
        "source_url": "https://example.test/team",
        "excerpt": "Builds things.",
        "saved": True,
        "now": NOW,
        "identifier": EMAIL,
        "profile_url": URL,
    }
    return save_contact(conn, **{**fields, **changes})


def ids(conn) -> list[int]:
    return [row["id"] for row in conn.execute("SELECT id FROM contacts ORDER BY id")]


@pytest.mark.parametrize(
    "person",
    [
        BY_PERSON,
        PersonKey(email=EMAIL),
        PersonKey(email=f"MAILTO:{EMAIL.upper()}"),
        PersonKey(profile_url=URL),
        PersonKey(profile_url=URL + "/"),
    ],
)
def test_opt_out_deletes_saved_and_unsaved_rows_for_every_owner(db_conn, person):
    save(db_conn, saved=True)
    save(db_conn, saved=False)
    save(db_conn, owner_id="owner-b")
    other = save(
        db_conn, name="Sam Keep", identifier="sam.keep@example.test", profile_url=URL + "-2"
    )
    opt_out_person(db_conn, person)
    assert ids(db_conn) == [other]


def test_namesake_at_another_company_is_left_alone(db_conn):
    namesake = save(
        db_conn, company="Other Foundry", identifier="pat@example.invalid", profile_url=None
    )
    save(db_conn)
    opt_out_person(db_conn, BY_PERSON)
    assert ids(db_conn) == [namesake]
    assert not is_person_suppressed(db_conn, PersonKey(NAME, "Other Foundry"))
    save(db_conn, company="Other Foundry", identifier="pat@example.invalid", profile_url=None)


@pytest.mark.parametrize("person", [PersonKey(name=NAME), PersonKey(company=COMPANY), PersonKey()])
def test_incomplete_person_is_refused_and_changes_nothing(db_conn, person):
    row = save(db_conn)
    with pytest.raises(ValueError, match="company"):
        opt_out_person(db_conn, person)
    assert ids(db_conn) == [row]
    assert db_conn.execute("SELECT COUNT(*) FROM suppressions").fetchone()[0] == 0


def test_name_without_company_is_ignored_when_an_email_is_given(db_conn):
    namesake = save(
        db_conn, company="Other Foundry", identifier="pat@example.invalid", profile_url=None
    )
    save(db_conn)
    opt_out_person(db_conn, PersonKey(name=NAME, email=EMAIL))
    assert ids(db_conn) == [namesake]


def test_opt_out_by_email_also_covers_rows_that_only_have_name_and_company(db_conn):
    """The stored record links the email to a name, so another owner's copy goes too."""
    save(db_conn)
    save(db_conn, owner_id="owner-b", identifier=NAME, profile_url=None)
    opt_out_person(db_conn, PersonKey(email=EMAIL))
    assert ids(db_conn) == []
    assert is_person_suppressed(db_conn, BY_PERSON)


def test_shared_mailbox_does_not_spread_a_named_opt_out(db_conn):
    shared = "jobs@example.test"
    save(db_conn, identifier=shared, profile_url=None)
    colleague = save(db_conn, name="Sam Keep", identifier=shared, profile_url=None)
    opt_out_person(db_conn, BY_PERSON)
    assert ids(db_conn) == [colleague]


def test_email_inside_an_excerpt_is_matched_whole(db_conn):
    save(db_conn, excerpt=f"Write to {EMAIL.title()}.", identifier=NAME, profile_url=None)
    other = save(
        db_conn,
        name="Sam Keep",
        excerpt=f"Write to x{EMAIL}.",
        identifier="Sam Keep",
        profile_url=None,
    )
    opt_out_person(db_conn, PersonKey(email=EMAIL))
    assert ids(db_conn) == [other]


@pytest.mark.parametrize(
    "changes",
    [
        {"identifier": f"mailto:{EMAIL}"},
        {"identifier": EMAIL + "/"},
        {"identifier": URL + "/"},
        {"identifier": "Sam Keep", "email": f"mailto:{EMAIL}"},
        {"identifier": "Sam Keep", "profile_url": URL + "/"},
        {"identifier": "Sam Keep", "excerpt": f"Write to {EMAIL}."},
        {"identifier": "new.address@example.test", "name": NAME, "company": f"{COMPANY}, Inc."},
    ],
)
def test_save_is_refused_for_every_form_of_an_opted_out_person(db_conn, changes):
    opt_out_person(db_conn, PersonKey(NAME, COMPANY, EMAIL, URL))
    unrelated = {"name": "Sam Keep", "profile_url": None}
    with pytest.raises(SuppressedContactError):
        save(db_conn, **{**unrelated, **changes})
    assert ids(db_conn) == []


def test_is_person_suppressed_matches_on_any_identifier(db_conn):
    assert not is_person_suppressed(db_conn, BY_PERSON)
    opt_out_person(db_conn, PersonKey(NAME, COMPANY, EMAIL, URL))
    assert is_person_suppressed(db_conn, BY_PERSON)
    assert is_person_suppressed(db_conn, PersonKey("Someone Else", "Elsewhere", email=EMAIL))
    assert is_person_suppressed(db_conn, PersonKey(profile_url=URL + "/"))
    assert not is_person_suppressed(db_conn, PersonKey("Sam Keep", COMPANY))


def test_unknown_company_counts_as_suppressed_when_that_name_opted_out(db_conn):
    """A posting may name no company; then a namesake cannot be told apart, so hide them."""
    opt_out_person(db_conn, BY_PERSON)
    assert is_person_suppressed(db_conn, PersonKey(name=NAME))
    assert not is_person_suppressed(db_conn, PersonKey(name="Sam Keep"))


def test_checking_nobody_is_an_error_not_a_pass(db_conn):
    with pytest.raises(ValueError):
        is_person_suppressed(db_conn, PersonKey())


@pytest.mark.parametrize("old", [NAME, "http://www.example.test/people/pat-opt"])
def test_opt_outs_recorded_before_this_change_still_count(db_conn, old):
    suppression.add_suppression(db_conn, old)
    assert is_person_suppressed(db_conn, PersonKey(NAME, COMPANY, profile_url=URL))


def test_suppression_table_never_holds_raw_details(db_conn):
    opt_out_person(db_conn, PersonKey(NAME, COMPANY, EMAIL, URL))
    rows = db_conn.execute("SELECT * FROM suppressions").fetchall()
    assert rows
    for row in rows:
        assert len(row["identifier_hmac"]) == 64
        int(row["identifier_hmac"], 16)
        datetime.fromisoformat(row["created_at"])


def test_suppression_and_deletion_happen_together_or_not_at_all(db_conn):
    row = save(db_conn)
    db_conn.execute(
        "CREATE TRIGGER fail BEFORE DELETE ON contacts BEGIN SELECT RAISE(ABORT, 'no'); END"
    )
    with pytest.raises(Exception, match="no"):
        opt_out_person(db_conn, BY_PERSON)
    assert ids(db_conn) == [row]
    assert not is_person_suppressed(db_conn, BY_PERSON)


def test_deleted_details_do_not_stay_in_the_database_file(tmp_path, suppression_key):  # noqa: ARG001
    path = tmp_path / "medici.db"
    conn = connect(path)
    init_schema(conn)
    save(conn, excerpt="Zephyrine marker text.")
    assert b"Zephyrine" in path.read_bytes()
    opt_out_person(conn, BY_PERSON)
    conn.close()
    assert b"Zephyrine" not in path.read_bytes()


def test_output_filter_uses_name_and_company(db_conn):
    opt_out_person(db_conn, BY_PERSON)
    shown = OutputPerson(
        name=NAME,
        company=COMPANY,
        role_label="team",
        source_url="https://example.test/team",
        excerpt="Builds things.",
        identifier="new.address@example.test",
    )
    assert exclude_suppressed(db_conn, [shown]) == []


def test_endpoint_accepts_a_name_with_a_company(db_conn):
    save(db_conn)
    body = json.dumps({"identifier": NAME, "company": COMPANY}).encode()
    assert handle_opt_out(db_conn, parse_opt_out_body(body)).status_code == 204
    assert ids(db_conn) == []


@pytest.mark.parametrize("extra", [{}, {"company": " "}, {"company": 5}])
def test_endpoint_refuses_a_name_without_a_company(extra):
    body = json.dumps({"identifier": NAME, **extra}).encode()
    with pytest.raises(ValueError, match="company") as caught:
        parse_opt_out_body(body)
    assert NAME not in str(caught.value)


def test_endpoint_request_repr_shows_no_details():
    request = parse_opt_out_body(json.dumps({"identifier": EMAIL}).encode())
    assert EMAIL not in repr(request)


def test_bare_name_opt_out_is_refused(db_conn):
    row = save(db_conn)
    with pytest.raises(ValueError, match="company"):
        opt_out(db_conn, NAME)
    assert ids(db_conn) == [row]
