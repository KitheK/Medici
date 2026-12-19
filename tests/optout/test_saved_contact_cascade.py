"""Opt-out removes matching contacts, saved or not, as well as adding the suppression row."""

from __future__ import annotations

from datetime import UTC, datetime

from medici.optout.service import opt_out
from medici.store.contacts import list_contacts, save_contact

IDENTIFIER = "saved.pat@example.test"
NOW = datetime(2026, 1, 15, 12, 0, 0, tzinfo=UTC)


def test_opt_out_deletes_saved_contact_matching_identifier(db_conn, suppression_key):
    save_contact(
        db_conn,
        name="Pat Saved",
        role_text="Engineer",
        owner_id="owner-a",
        company="Example Robotics",
        source_url="https://example.test/team",
        excerpt=f"Contact {IDENTIFIER} on the team page.",
        saved=True,
        now=NOW,
        identifier=IDENTIFIER,
        suppression_key=suppression_key,
    )
    save_contact(
        db_conn,
        name="Alex Keep",
        role_text="Recruiter",
        owner_id="owner-a",
        company="Example Robotics",
        source_url="https://example.test/hr",
        excerpt="Alex Keep alex.keep@example.test",
        saved=True,
        now=NOW,
        identifier="alex.keep@example.test",
        suppression_key=suppression_key,
    )
    assert len(list_contacts(db_conn, owner_id="owner-a", now=NOW)) == 2

    opt_out(db_conn, IDENTIFIER, key=suppression_key)

    remaining = list_contacts(db_conn, owner_id="owner-a", now=NOW)
    assert len(remaining) == 1
    assert remaining[0].name == "Alex Keep"


def test_opt_out_deletes_unsaved_rows_at_once(db_conn, suppression_key):
    save_contact(
        db_conn,
        name="Pat Draft",
        role_text="Engineer",
        owner_id="owner-a",
        company="Example Robotics",
        source_url="https://example.test/team",
        excerpt=f"Pat Draft {IDENTIFIER}",
        saved=False,
        now=NOW,
        identifier=IDENTIFIER,
        suppression_key=suppression_key,
    )
    opt_out(db_conn, IDENTIFIER, key=suppression_key)
    assert list_contacts(db_conn, owner_id="owner-a", now=NOW) == []
