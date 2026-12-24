"""The saved list over HTTP: saved only on a click, exported, deleted, and cleared by an opt-out."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from medici.api.stages import load_stages
from medici.listings import store
from medici.listings.models import ListingPerson, RawListing
from medici.optout.service import PersonKey
from medici.store.contacts import suppress_and_delete

pytestmark = pytest.mark.integration

KEY = "test-only-suppression-key-32-bytes-min!!"
COMPANY = "Quillfeather Labs"
SAVED_KEYS = {
    "id",
    "name",
    "company",
    "role_text",
    "source_url",
    "excerpt",
    "saved_at",
    "last_verified_at",
    "expires_at",
    "stale_since",
}


def _person(name: str, label: str) -> ListingPerson:
    return ListingPerson(
        id=None,
        name=name,
        role_text="Campus recruiter" if label == "recruiter" else "Platform engineer",
        label=label,
        confidence="high",
        source_url="https://quillfeather.example.test/team",
        excerpt=f"{name} works on campus hiring",
        company_confirmed=True,
        email=f"{name.split()[0].lower()}@quillfeather.example.test",
        email_alternate=None,
        email_sources=(),
        no_guess_reason=None,
    )


class Real:
    """The real stages on a new database: one listing with two people."""

    def __init__(self, start, database) -> None:
        # A server with the real refresh would start reading the live lists as it opens.
        self.stages = replace(load_stages(database), refresh=None)
        self.client = start(self.stages)
        now = datetime.now(UTC)
        raw = RawListing(
            source="pasted",
            company=COMPANY,
            title="Platform intern",
            url="https://quillfeather.example.test/jobs/3",
            locations=("Toronto, ON",),
            posted_at=None,
        )
        with self.stages.connect() as conn:
            store.add_listings(conn, [raw], now=now)
            self.listing_id = store.list_live(conn, now=now)[0].id
            people = [_person("Morgan Vale", "recruiter"), _person("Ines Quarrie", "team")]
            store.save_people(conn, self.listing_id, people, now=now)

    def people(self):
        return self.client.get(f"/api/listings/{self.listing_id}").json["people"]

    def save(self, place: int = 0):
        return self.client.post(f"/api/people/{self.people()[place]['id']}/save")

    def saved(self):
        return self.client.get("/api/saved").json["saved"]

    def run(self, sql: str, *values):
        with self.stages.connect() as conn:
            rows = conn.execute(sql, values).fetchall()
            conn.commit()
        return rows


@pytest.fixture
def real(start, tmp_path, monkeypatch) -> Real:
    monkeypatch.setenv("MEDICI_SUPPRESSION_KEY", KEY)
    return Real(start, tmp_path / "medici.db")


def test_looking_at_people_saves_nobody(client, researched, real):
    assert [person["saved"] for person in researched["people"]] == [False] * 3
    assert client.get("/api/saved").json == {"saved": []}
    assert [person["saved"] for person in real.people()] == [False, False]
    assert real.saved() == []


def test_a_click_saves_one_person_and_a_second_click_changes_nothing(real):
    first, again = real.save(), real.save()
    assert (first.status, again.status) == (201, 200)
    assert first.json == again.json
    row = first.json["saved"]
    assert set(row) == SAVED_KEYS
    assert (row["name"], row["company"], row["stale_since"]) == ("Morgan Vale", COMPANY, None)
    assert real.saved() == [row]
    assert [person["saved"] for person in real.people()] == [True, False]
    life = datetime.fromisoformat(row["expires_at"]) - datetime.fromisoformat(row["saved_at"])
    assert life == timedelta(days=180)


def test_the_demo_works_the_same_way(client, researched):
    person = researched["people"][0]
    assert client.post(f"/api/people/{person['id']}/save").status == 201
    reply = client.post(f"/api/people/{person['id']}/save")
    assert reply.status == 200
    rows = client.get("/api/saved").json["saved"]
    assert [set(row) for row in rows] == [SAVED_KEYS]
    assert [row["name"] for row in client.get("/api/saved/export").json["contacts"]] == [
        person["name"]
    ]
    assert client.post(f"/api/saved/{rows[0]['id']}/delete").json == {"deleted": 1}
    assert client.post(f"/api/saved/{rows[0]['id']}/delete").status == 404
    client.post(f"/api/people/{person['id']}/save")
    assert client.post("/api/saved/delete-all").json == {"deleted": 1}
    client.post(f"/api/people/{person['id']}/save")
    client.post(f"/api/people/{person['id']}/opt-out")
    assert client.get("/api/saved").json == {"saved": []}


def test_marking_an_address_keeps_showing_the_person_as_saved(real):
    real.save()
    person_id = real.people()[0]["id"]
    reply = real.client.post(f"/api/people/{person_id}/guess", {"status": "confirmed"})
    assert reply.json["person"]["saved"] is True


def test_the_guessed_address_is_not_kept_in_the_saved_list(real):
    real.save()
    assert b"morgan@" not in real.client.get("/api/saved").body
    assert b"morgan@" not in real.client.get("/api/saved/export").body
    columns = [tuple(row) for row in real.run("SELECT * FROM contacts")]
    assert "morgan@" not in repr(columns)


def test_saving_needs_the_opt_out_key(real, monkeypatch):
    monkeypatch.delenv("MEDICI_SUPPRESSION_KEY")
    reply = real.save()
    assert (reply.status, reply.json["error"]["code"]) == (503, "key_needed")
    assert reply.json["error"]["message"] == (
        "Under Keys in your profile, create the opt-out key. Nobody was saved."
    )
    assert real.saved() == []


def test_someone_who_opted_out_cannot_be_saved(real):
    person_id = real.people()[0]["id"]
    with real.stages.connect() as conn:  # recorded elsewhere, while the card was still open
        suppress_and_delete(conn, PersonKey("Morgan Vale", COMPANY), key=KEY.encode())
    reply = real.client.post(f"/api/people/{person_id}/save")
    assert (reply.status, reply.json["error"]["code"]) == (409, "opted_out")
    assert b"Morgan" not in reply.body
    assert real.saved() == []


def test_the_export_holds_what_was_saved_and_no_internals(real):
    real.save()
    data = real.client.get("/api/saved/export").json
    assert set(data) == {"exported_at", "contacts"}
    assert [row["name"] for row in data["contacts"]] == ["Morgan Vale"]
    assert "owner" not in repr(data) and "hmac" not in repr(data)


def test_one_or_all_can_be_deleted(real):
    first = real.save(0).json["saved"]["id"]
    real.save(1)
    assert real.client.post(f"/api/saved/{first}/delete").json == {"deleted": 1}
    assert [row["name"] for row in real.saved()] == ["Ines Quarrie"]
    assert real.client.post(f"/api/saved/{first}/delete").status == 404
    real.save(0)
    assert real.client.post("/api/saved/delete-all").json == {"deleted": 2}
    assert real.saved() == []
    assert real.run("SELECT id FROM contacts") == []
    assert [person["saved"] for person in real.people()] == [False, False]


def test_a_saved_person_outlives_the_listing(real):
    real.save()
    real.run("DELETE FROM listings")
    assert [row["name"] for row in real.saved()] == ["Morgan Vale"]


@pytest.mark.parametrize("listing", ["live", "gone"])
def test_an_opt_out_removes_the_person_from_the_saved_list(real, listing):
    real.save(0)
    real.save(1)
    if listing == "live":
        person_id = real.people()[0]["id"]
        assert real.client.post(f"/api/people/{person_id}/opt-out").status == 200
    else:
        real.run("DELETE FROM listings")
        body = {"name": "Morgan Vale", "company": COMPANY}
        assert real.client.post("/api/opt-out", body).status == 200
    assert [row["name"] for row in real.saved()] == ["Ines Quarrie"]


def test_a_person_past_180_days_is_deleted_not_just_hidden(real):
    real.save()
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    real.run("UPDATE contacts SET expires_at = ?", past)
    assert real.saved() == []
    assert real.run("SELECT id FROM contacts") == []


def test_a_person_whose_page_is_gone_says_since_when(real):
    from medici.network.verify import CHECKS_TABLE, init_checks

    contact_id = real.save().json["saved"]["id"]
    with real.stages.connect() as conn:
        init_checks(conn)
    since = datetime.now(UTC).isoformat()
    real.run(f"INSERT INTO {CHECKS_TABLE} VALUES (?, ?)", contact_id, since)
    assert [row["stale_since"] for row in real.saved()] == [since]


def test_unknown_people_cannot_be_saved(real):
    assert real.client.post("/api/people/9999/save").status == 404
