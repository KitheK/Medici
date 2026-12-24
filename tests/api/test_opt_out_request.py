"""POST /api/opt-out: someone asked not to be contacted. They give a name and company, and an email
if known, which is what research checks before it suggests anyone (``research/run.py``)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from medici.api.stages import load_stages

KEY = "test-only-suppression-key-32-bytes-min!!"
NAME = "Morgan Vale"
COMPANY = "Quillfeather Labs"
EMAIL = "morgan.vale@quillfeather.example.test"


def real_stages(database):
    """All but the refresh: a new database is due one, so the server would read live job boards."""
    return replace(load_stages(database), refresh=None)


def test_a_name_and_company_remove_the_person_and_are_not_echoed(client, researched):
    target = researched["people"][0]
    listing = researched["listing"]
    body = {"name": target["name"], "company": listing["company"], "email": target["email"]}
    reply = client.post("/api/opt-out", body)
    assert reply.status == 200
    assert reply.json == {"recorded": True}
    assert target["name"].encode() not in reply.body
    people = client.get(f"/api/listings/{listing['id']}").json["people"]
    assert target["name"] not in [p["name"] for p in people]
    again = client.post(f"/api/listings/{listing['id']}/research").json["people"]
    assert target["name"] not in [p["name"] for p in again]


def test_the_email_is_optional(client, researched):
    target = researched["people"][0]
    listing = researched["listing"]
    body = {"name": target["name"], "company": listing["company"]}
    assert client.post("/api/opt-out", body).json == {"recorded": True}
    people = client.get(f"/api/listings/{listing['id']}").json["people"]
    assert target["name"] not in [p["name"] for p in people]


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"company": COMPANY}, "name"),
        ({"name": "   ", "company": COMPANY}, "name"),
        ({"name": 7, "company": COMPANY}, "name"),
        ({"name": "!!!", "company": COMPANY}, "name"),
        ({"name": NAME, "company": "-- ."}, "company"),
        ({"name": NAME}, "company"),
        ({"name": NAME, "company": " "}, "company"),
        ({"name": NAME, "company": COMPANY, "email": "not an address"}, "email"),
        ({"name": NAME, "company": COMPANY, "email": 3}, "email"),
        # Research never looks a profile link up, so one cannot stand in for an email.
        ({"name": NAME, "company": COMPANY, "email": "https://profiles.example.test/m"}, "email"),
    ],
)
def test_malformed_requests_name_the_field_and_change_nothing(client, researched, body, field):
    reply = client.post("/api/opt-out", body)
    assert reply.status == 422
    assert set(reply.json["error"]["fields"]) == {field}
    assert NAME.encode() not in reply.body
    listing_id = researched["listing"]["id"]
    assert client.get(f"/api/listings/{listing_id}").json["people"] == researched["people"]


def test_a_body_that_is_not_an_object_is_refused(client):
    assert client.post("/api/opt-out", [NAME, COMPANY]).status == 422


def test_only_post_is_allowed(client):
    assert client.get("/api/opt-out").status == 405


def test_real_stages_need_the_suppression_key(start, tmp_path, monkeypatch):
    monkeypatch.delenv("MEDICI_SUPPRESSION_KEY", raising=False)
    client = start(real_stages(tmp_path / "medici.db"))
    reply = client.post("/api/opt-out", {"name": NAME, "company": COMPANY, "email": EMAIL})
    assert reply.status == 503
    assert reply.json["error"]["code"] == "key_needed"
    assert b"Morgan" not in reply.body


def _listing_with(conn, store) -> int:
    from medici.listings.models import ListingPerson, RawListing

    now = datetime.now(UTC)
    raw = RawListing(
        source="pasted",
        company=COMPANY,
        title="Platform intern",
        url="https://jobs.quillfeather.example.test/platform-intern",
        locations=("Toronto, ON",),
        posted_at=now,
        company_domain="quillfeather.example.test",
    )
    store.add_listings(conn, [raw], now=now)
    listing_id = store.list_live(conn, now=now)[0].id
    person = ListingPerson(
        id=None,
        name=NAME,
        role_text="Engineering manager",
        label="team",
        confidence="medium",
        source_url="https://quillfeather.example.test/team",
        excerpt=f"{NAME} leads the platform team",
        company_confirmed=True,
        email=EMAIL,
        email_alternate=None,
        email_sources=(),
        no_guess_reason=None,
    )
    store.save_people(conn, listing_id, [person], now=now)
    return listing_id


def test_real_stages_remove_the_person_and_keep_keyed_hashes_only(start, tmp_path, monkeypatch):
    from medici.listings import store
    from medici.optout.service import PersonKey, is_person_suppressed

    monkeypatch.setenv("MEDICI_SUPPRESSION_KEY", KEY)
    stages = real_stages(tmp_path / "medici.db")
    with stages.connect() as conn:
        listing_id = _listing_with(conn, store)
        assert [p.name for p in store.list_people(conn, listing_id, now=datetime.now(UTC))]
    client = start(stages)
    body = {"name": NAME, "company": COMPANY, "email": EMAIL}
    assert client.post("/api/opt-out", body).json == {"recorded": True}
    with stages.connect() as conn:
        assert store.list_people(conn, listing_id, now=datetime.now(UTC)) == []
        # What research asks before it suggests anyone: name and company, then with the guess.
        key = KEY.encode()
        assert is_person_suppressed(conn, PersonKey(name=NAME, company=COMPANY), key=key)
        assert is_person_suppressed(conn, PersonKey(email=EMAIL), key=key)
        stored = [tuple(row) for row in conn.execute("SELECT * FROM suppressions")]
    assert stored
    assert all(
        part not in str(value).lower()
        for row in stored
        for value in row
        for part in ("morgan", "vale", "quillfeather")
    )
