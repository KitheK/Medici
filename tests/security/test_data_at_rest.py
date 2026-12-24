"""What the database file holds: contact emails only as HMACs, and deleted people overwritten."""

from __future__ import annotations

import re
from datetime import UTC, datetime

import pytest

from medici.api.app import HOST
from medici.optout.service import PersonKey, opt_out_person
from medici.store.contacts import save_contact
from medici.store.db import connect, init_schema

KEY = b"test-only-suppression-key-32-bytes-min!!"
NOW = datetime(2026, 12, 23, tzinfo=UTC)
EMAIL = "robin.quill@northwind.example.test"
PROFILE = "https://profiles.example.test/robin-quill"
NAME = "Robin Quillfeather"


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "medici.db"
    conn = connect(path)
    init_schema(conn)
    save_contact(
        conn,
        owner_id="owner-a",
        name=NAME,
        company="Northwind Example",
        role_text="Recruiter",
        source_url="https://northwind.example.test/team",
        excerpt="Robin hires for the platform team.",
        saved=True,
        now=NOW,
        identifier=EMAIL,
        email=EMAIL,
        profile_url=PROFILE,
        suppression_key=KEY,
    )
    yield path, conn
    conn.close()


def _file_bytes(conn, path) -> bytes:
    conn.commit()
    return path.read_bytes()


def test_a_contacts_email_and_profile_are_never_written_to_disk(database):
    path, conn = database
    on_disk = _file_bytes(conn, path).lower()
    assert EMAIL.encode() not in on_disk
    assert PROFILE.encode() not in on_disk
    assert NAME.encode().lower() in on_disk  # the check can see plain text in the file


def test_opt_outs_hold_only_hmacs(database):
    path, conn = database
    opt_out_person(conn, PersonKey(NAME, "Northwind Example", EMAIL), key=KEY)
    rows = conn.execute("SELECT identifier_hmac FROM suppressions").fetchall()
    assert rows and all(re.fullmatch(r"[0-9a-f]{64}", digest) for (digest,) in rows)


def test_an_opted_out_person_is_overwritten_on_disk(database):
    path, conn = database
    opt_out_person(conn, PersonKey(NAME, "Northwind Example", EMAIL), key=KEY)
    assert NAME.encode().lower() not in _file_bytes(conn, path).lower()


def test_secure_delete_and_foreign_keys_are_on_for_every_connection(tmp_path):
    conn = connect(tmp_path / "other.db")
    assert conn.execute("PRAGMA secure_delete").fetchone()[0] == 1
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    conn.close()


def test_the_local_server_listens_only_on_this_computer():
    assert HOST == "127.0.0.1"
