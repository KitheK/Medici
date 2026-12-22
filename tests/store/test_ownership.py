"""Every contact has an owner, a company and a last-verified date; reads are per owner."""

from __future__ import annotations

from datetime import timedelta

import pytest

from medici.store import contacts

FIELDS = {
    "name": "Avery Lattice",
    "role_text": "Engineering",
    "source_url": "https://careers.example.test/team",
    "excerpt": "Avery Lattice leads platform engineering.",
    "identifier": "avery.lattice@example.test",
    "saved": True,
    "owner_id": "owner-a",
    "company": "Example Robotics",
}


def test_contact_keeps_owner_company_and_last_verified(db_conn, frozen_now):
    row_id = contacts.save_contact(db_conn, now=frozen_now, **FIELDS)
    got = contacts.get_contact(db_conn, row_id, owner_id="owner-a")
    assert got is not None
    assert (got.owner_id, got.company) == ("owner-a", "Example Robotics")
    assert got.last_verified_at == frozen_now
    assert got.expires_at == got.last_verified_at + timedelta(days=180)


@pytest.mark.parametrize("field", ["owner_id", "company"])
def test_owner_and_company_are_required(db_conn, frozen_now, field):
    without = {k: v for k, v in FIELDS.items() if k != field}
    with pytest.raises(TypeError):
        contacts.save_contact(db_conn, now=frozen_now, **without)
    with pytest.raises(ValueError, match=field):
        contacts.save_contact(db_conn, now=frozen_now, **{**FIELDS, field: "  "})


@pytest.mark.privacy
def test_one_owner_never_reads_another_owners_contacts(db_conn, frozen_now):
    row_id = contacts.save_contact(db_conn, now=frozen_now, **FIELDS)
    assert contacts.get_contact(db_conn, row_id, owner_id="owner-b") is None
    assert contacts.list_contacts(db_conn, owner_id="owner-b", now=frozen_now) == []
    assert len(contacts.list_contacts(db_conn, owner_id="owner-a", now=frozen_now)) == 1


@pytest.mark.parametrize("read", ["get", "list"])
def test_reads_without_an_owner_are_refused(db_conn, read):
    with pytest.raises(TypeError):
        if read == "get":
            contacts.get_contact(db_conn, 1)
        else:
            contacts.list_contacts(db_conn)


@pytest.mark.privacy
def test_contacts_table_keeps_only_hmacs_of_email_and_profile_url(db_conn, frozen_now):
    contacts.save_contact(
        db_conn, now=frozen_now, profile_url="https://example.test/people/avery", **FIELDS
    )
    stored = " ".join(str(v) for v in tuple(db_conn.execute("SELECT * FROM contacts").fetchone()))
    assert "avery.lattice@example.test" not in stored
    assert "people/avery" not in stored
