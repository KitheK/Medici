"""Your data over the API: counted, downloaded and deleted, on temporary folders only."""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from medici.api.stages import load_stages
from medici.listings.models import RawListing
from medici.listings.store import add_listings, list_live, save_draft
from medici.logos.folder import logo_name
from medici.settings import choice, keys, keystore
from medici.settings.choice import Choice
from tests.logos.test_logo_source import png
from tests.profile.profile_samples import SECTIONS, section

pytestmark = pytest.mark.integration

PNG = png(64)
VALUES = {"anthropic": "invented-key-value-0008", "openai": "invented-key-value-0009"}
COMPANY = "Brightloom Robotics"
OPTED_OUT = {"name": "Dorian Pellwick", "company": COMPANY}
NOTHING_LEFT = {"facts": 0, "drafts": 0, "saved_people": 0, "keys": 1, "opt_outs": 1}


@pytest.fixture
def stages(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDICI_KEYS_DIR", str(tmp_path / "keys"))
    monkeypatch.setenv("MEDICI_LOGOS_DIR", str(tmp_path / "logos"))
    for name in (
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY",
        "MEDICI_SUPPRESSION_KEY",
        "MEDICI_SUPPRESSION_KEY_FILE",
    ):
        monkeypatch.delenv(name, raising=False)
    return replace(load_stages(tmp_path / "medici.db"), refresh=None)


@pytest.fixture
def full(start, stages, tmp_path):
    """Medici with one of everything."""
    client = start(stages)
    for version, name in enumerate(SECTIONS):
        reply = client.put(f"/api/profile/{name}", {"version": version, "value": section(name)})
        assert reply.status == 200
    for name, value in VALUES.items():
        client.put(f"/api/keys/{name}", {"value": value})
    client.post("/api/keys/opt_outs/create")
    assert client.post("/api/opt-out", OPTED_OUT).status == 200
    now = datetime.now(UTC)
    with stages.connect() as conn:
        add_listings(
            conn,
            [RawListing("pasted", COMPANY, "Intern", "", (), None, None, None)],
            now=now,
        )
        listing = list_live(conn, now=now)[0].id
        save_draft(conn, listing, "email", {"subject": "Hi", "body": "Wren", "person_id": 1})
        conn.execute(
            "INSERT INTO contacts (owner_id, name, company, role_text, source_url, excerpt, saved,"
            " contact_point_hmacs, last_verified_at, expires_at, created_at) VALUES ('local',"
            " 'Robin Quillfeather', 'Oakmoss', 'Recruiter', 'https://oakmoss.example.test', 'x',"
            " 1, ?, ?, '2999-01-01T00:00:00+00:00', ?)",
            ("cd" * 32, now.isoformat(), now.isoformat()),
        )
        conn.commit()
    (tmp_path / "logos").mkdir()
    (tmp_path / "logos" / logo_name("brightloom.example")).write_bytes(PNG)
    return client


def remove(client, what):
    return client.post("/api/data/delete", {"what": what})


def code(reply):
    return reply.status, reply.json["error"]["code"]


def logos_in(folder: Path) -> list[Path]:
    return list((folder / "logos").glob("*.logo"))


def opt_outs_in(folder: Path) -> list[str]:
    conn = sqlite3.connect(folder / "medici.db")
    try:
        return [row[0] for row in conn.execute("SELECT identifier_hmac FROM suppressions")]
    finally:
        conn.close()


def test_the_counts(full):
    reply = full.get("/api/data")
    assert (reply.status, reply.json) == (
        200,
        {"facts": 16, "drafts": 1, "saved_people": 1, "keys": 3, "opt_outs": 1},
    )


@pytest.mark.privacy
def test_the_download_never_holds_a_key_or_an_opt_out(full, tmp_path):
    reply = full.get("/api/data/export")
    assert reply.status == 200
    assert reply.json["facts"]["about"] == SECTIONS["about"]
    assert reply.json["saved_people"][0]["name"] == "Robin Quillfeather"
    secrets = [
        *VALUES.values(),
        keys.stored("opt_outs"),
        *opt_outs_in(tmp_path),
        "cd" * 32,
        "Dorian",
    ]
    assert not [secret for secret in secrets if secret.encode() in reply.body]


def test_deleting_facts_leaves_preferences_drafts_people_keys_and_logos(full, tmp_path):
    before = full.get("/api/data").json
    reply = remove(full, "facts")
    assert (reply.status, reply.json) == (200, {"deleted": True})
    assert full.get("/api/data").json == {**before, "facts": 0}
    assert full.get("/api/profile").json["preferences"] == SECTIONS["preferences"]
    assert logos_in(tmp_path)


@pytest.mark.privacy
def test_deleting_everything_keeps_only_opt_outs_and_their_key(full, tmp_path):
    hashes = opt_outs_in(tmp_path)
    key = keys.stored("opt_outs")
    # A key for Logo.dev, which Medici no longer uses, may still be there from before.
    keystore.KeyStore(tmp_path / "keys").write("logos", "sk_invented_000008")
    assert remove(full, "everything").json == {"deleted": True}
    assert full.get("/api/data").json == NOTHING_LEFT
    assert keys.stored("opt_outs") == key
    assert [path.name for path in (tmp_path / "keys").iterdir()] == ["opt_outs.key"]
    assert logos_in(tmp_path) == []
    profile = full.get("/api/profile").json
    assert (profile["about"]["name"], profile["preferences"]["places"]) == ("", [])
    # The same key and hashes, so the person who asked to be left out is still recognised.
    assert hashes and opt_outs_in(tmp_path) == hashes


@pytest.mark.privacy
@pytest.mark.parametrize("what", ["facts", "everything"])
def test_another_open_tab_cannot_save_old_facts_back(full, what):
    version = full.get("/api/profile").json["version"]
    remove(full, what)
    old = {"version": version, "value": section("about")}
    assert code(full.put("/api/profile/about", old)) == (409, "changed_elsewhere")
    assert full.get("/api/data").json["facts"] == 0


def test_a_key_set_in_the_terminal_is_not_counted_and_stays(full, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "invented-terminal-key")
    assert remove(full, "everything").status == 200
    assert full.get("/api/data").json["keys"] == 1  # the opt-out key
    found = full.get("/api/keys").json["keys"][0]
    assert found == {"name": "anthropic", "state": "set", "from": "terminal"}


@pytest.mark.privacy
def test_a_file_that_cannot_be_deleted_is_named_and_the_rest_goes(full, tmp_path, monkeypatch):
    stuck, unlink = {"anthropic.key", logo_name("brightloom.example")}, Path.unlink

    def refuse(self, *args, **options):
        if self.name in stuck:
            raise PermissionError
        unlink(self, *args, **options)

    monkeypatch.setattr(Path, "unlink", refuse)
    reply = remove(full, "everything")
    assert code(reply) == (500, "partly_deleted")
    message = reply.json["error"]["message"]
    assert "the Anthropic key or some company logos" in message
    assert "Logo.dev" not in message
    after = full.get("/api/data").json
    assert (after["facts"], after["drafts"], after["saved_people"], after["keys"]) == (0, 0, 0, 2)
    monkeypatch.undo()


@pytest.mark.privacy
def test_when_the_database_refuses_nothing_at_all_is_deleted(full, tmp_path):
    with sqlite3.connect(tmp_path / "medici.db") as conn:
        conn.execute(
            "CREATE TRIGGER stop BEFORE DELETE ON contacts BEGIN SELECT RAISE(ABORT, 'no'); END"
        )
    conn.close()
    before = full.get("/api/data").json
    assert code(remove(full, "everything")) == (500, "not_deleted")
    assert full.get("/api/data").json == before
    assert logos_in(tmp_path)


@pytest.mark.privacy
def test_a_draft_being_written_is_not_saved_after_the_delete(start, stages, full):
    """It was given the facts before they were deleted, so the delete waits for the user."""
    begun, finish = threading.Event(), threading.Event()

    def slow(_facts, _text):
        begun.set()
        assert finish.wait(10)
        raise AssertionError("nothing to keep")

    client = start(replace(stages, draft_resume=slow))
    listing = client.get("/api/listings").json["listings"][0]["id"]
    writing = threading.Thread(
        target=client.post, args=(f"/api/listings/{listing}/drafts/resume", {})
    )
    writing.start()
    assert begun.wait(10)
    before = client.get("/api/data").json
    assert code(remove(client, "everything")) == (409, "busy")
    assert client.get("/api/data").json == before
    finish.set()
    writing.join(10)
    assert remove(client, "everything").status == 200


@pytest.mark.parametrize("body", [{}, [], {"what": "keys"}, {"what": "facts", "more": 1}])
def test_what_to_delete_must_be_said(full, body):
    before = full.get("/api/data").json
    assert full.post("/api/data/delete", body).status == 422
    assert full.get("/api/data").json == before


@pytest.mark.privacy
def test_without_a_key_store_no_real_file_is_counted_or_deleted(full, start, stages, tmp_path):
    """Without one, the keys and logos of whoever runs Medici are never touched."""
    bare = start(replace(stages, keys=None))
    assert bare.get("/api/data").json["keys"] == 0
    assert remove(bare, "everything").status == 200
    assert keys.stored("anthropic") == VALUES["anthropic"]
    assert logos_in(tmp_path)


@pytest.mark.privacy
@pytest.mark.parametrize("name", ["openai", "gemini"])
def test_deleting_everything_removes_every_providers_key_and_the_choice(full, name):
    keys.save(name, "invented-provider-key-08")
    choice.save(name, None, ["gemini"])
    assert remove(full, "everything").status == 200
    assert keys.stored(name) is None
    assert choice.current() == Choice("anthropic", "anthropic")
