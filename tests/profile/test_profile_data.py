"""What is counted, downloaded and deleted, on a real database file."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from medici.listings.models import RawListing
from medici.listings.store import add_listings, init_listings, list_live, save_draft
from medici.network import LOCAL_OWNER
from medici.profile import data
from medici.profile.store import ChangedElsewhere, load, save_section
from medici.store.contacts import save_contact
from medici.store.db import connect, init_schema
from tests.profile.profile_samples import SECTIONS, section

NOW = datetime(2026, 12, 24, tzinfo=UTC)
KEY = b"test-only-suppression-key-32-bytes-min!!"
DIGEST = "ab" * 32
PERSON = "Robin Quillfeather"
DRAFT = {"subject": "Hello", "body": "Dear Robin, from Wren", "person_id": 7}


def listing(n: int = 1) -> RawListing:
    return RawListing(
        source="pasted",
        company=f"Northwind {n}",
        title="Developer Intern",
        url=f"https://northwind.example.test/jobs/{n}",
        locations=(),
        posted_at=None,
        company_domain=None,
        description=None,
    )


def person(conn, *, owner=LOCAL_OWNER, saved=True, name=PERSON):
    save_contact(
        conn,
        owner_id=owner,
        name=name,
        company="Northwind 1",
        role_text="Recruiter",
        source_url="https://northwind.example.test/team",
        excerpt=f"{name} hires interns.",
        saved=saved,
        now=NOW,
        identifier=name,
        suppression_key=KEY,
    )


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "medici.db"
    conn = connect(path)
    init_schema(conn)
    init_listings(conn)
    for version, name in enumerate(SECTIONS):
        save_section(conn, name, section(name), version=version)
    add_listings(conn, [listing()], now=NOW)
    listing_id = list_live(conn, now=NOW)[0].id
    save_draft(conn, listing_id, "email", DRAFT, now=NOW)
    person(conn)
    conn.execute("INSERT INTO suppressions VALUES (?, '2026-12-01')", (DIGEST,))
    conn.commit()
    yield conn, path
    conn.close()


def rows(conn, table: str) -> int:
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_it_counts_what_is_held(database):
    conn, _ = database
    # Five contact details, a school, a job, a project, five skills, a certificate, two languages.
    assert data.counts(conn, now=NOW) == {
        "facts": 16,
        "drafts": 1,
        "saved_people": 1,
        "opt_outs": 1,
    }


def test_with_nothing_held_every_count_is_nought(tmp_path):
    conn = connect(tmp_path / "empty.db")
    init_schema(conn)
    init_listings(conn)
    assert set(data.counts(conn, now=NOW).values()) == {0}
    assert data.export(conn, now=NOW)["drafts"] == []
    conn.close()


def test_what_has_expired_is_neither_counted_nor_downloaded(database):
    conn, _ = database
    later = NOW + timedelta(days=200)
    assert data.counts(conn, now=later)["drafts"] == 0
    assert data.counts(conn, now=later)["saved_people"] == 0
    assert data.export(conn, now=later)["saved_people"] == []


@pytest.mark.privacy
def test_the_download_holds_what_is_the_users_and_no_opt_out(database):
    conn, _ = database
    file = data.export(conn, now=NOW)
    assert set(file) == {"exported_at", "facts", "preferences", "drafts", "saved_people"}
    assert file["preferences"] == SECTIONS["preferences"]
    assert file["facts"] == {k: v for k, v in SECTIONS.items() if k != "preferences"}
    assert file["drafts"] == [
        {
            "company": "Northwind 1",
            "title": "Developer Intern",
            "url": "https://northwind.example.test/jobs/1",
            "kind": "email",
            "content": {"subject": "Hello", "body": "Dear Robin, from Wren"},
        }
    ]
    assert [found["name"] for found in file["saved_people"]] == [PERSON]
    words = json.dumps(file)
    hashes = conn.execute("SELECT contact_point_hmacs FROM contacts").fetchone()[0].split()
    assert not any(digest in words for digest in (DIGEST, *hashes))


def test_deleting_facts_leaves_everything_else(database):
    conn, _ = database
    before = load(conn)
    data.delete_facts(conn)
    after = load(conn)
    assert (after.facts, after.preferences) == (None, before.preferences)
    assert data.counts(conn, now=NOW) == {
        "facts": 0,
        "drafts": 1,
        "saved_people": 1,
        "opt_outs": 1,
    }


@pytest.mark.privacy
def test_deleting_everything_keeps_only_opt_outs(database):
    conn, _ = database
    person(conn, owner="legacy", name="Ines Calloway")  # kept by the first release
    person(conn, saved=False, name="Tam Orrick")
    data.delete_everything(conn)
    assert (load(conn).facts, load(conn).preferences) == (None, {})
    assert (rows(conn, "listing_drafts"), rows(conn, "contacts")) == (0, 0)
    assert conn.execute("SELECT identifier_hmac FROM suppressions").fetchone()[0] == DIGEST
    assert rows(conn, "listings") == 1


@pytest.mark.privacy
@pytest.mark.parametrize("delete", [data.delete_facts, data.delete_everything])
def test_an_open_page_cannot_write_old_facts_back(database, delete):
    conn, _ = database
    version = load(conn).version
    delete(conn)
    with pytest.raises(ChangedElsewhere):
        save_section(conn, "about", section("about"), version=version)
    assert load(conn).facts is None


@pytest.mark.privacy
def test_facts_saved_before_there_were_versions_cannot_come_back_either(tmp_path):
    conn = connect(tmp_path / "old.db")
    init_schema(conn)
    init_listings(conn)
    conn.execute('INSERT INTO user_facts VALUES (1, \'{"not": "readable"}\')')
    conn.commit()
    data.delete_facts(conn)  # facts that cannot be read can still be deleted
    assert (load(conn).facts, load(conn).version) == (None, 1)
    conn.close()


@pytest.mark.privacy
def test_what_was_deleted_is_overwritten_on_disk(database):
    conn, path = database
    secrets = [b"wren@example.test", b"Quillmark", b"Quillhaven", b"Dear Robin", PERSON.encode()]
    assert all(secret in path.read_bytes() for secret in secrets)
    data.delete_everything(conn)
    for file in path.parent.glob("medici.db*"):
        assert not [secret for secret in secrets if secret in file.read_bytes()]


@pytest.mark.privacy
def test_it_is_all_or_nothing(database):
    conn, _ = database
    conn.execute(
        "CREATE TRIGGER stop BEFORE DELETE ON contacts BEGIN SELECT RAISE(ABORT, 'stop'); END"
    )
    before, held = load(conn), data.counts(conn, now=NOW)
    with pytest.raises(Exception, match="stop"):
        data.delete_everything(conn)
    assert load(conn) == before
    assert data.counts(conn, now=NOW) == held
