"""POST /api/opt-out: someone asked not to be contacted, by email, profile link or name."""

from __future__ import annotations

import pytest

from medici.api.stages import load_stages

KEY = "test-only-suppression-key-32-bytes-min!!"


def test_an_email_opt_out_removes_the_person_and_is_not_echoed(client, researched):
    target = next(p for p in researched["people"] if p["email"])
    listing_id = researched["listing"]["id"]
    reply = client.post("/api/opt-out", {"identifier": target["email"].upper()})
    assert reply.status == 200
    assert reply.json == {"recorded": True}
    assert target["email"].encode() not in reply.body.lower()
    people = client.get(f"/api/listings/{listing_id}").json["people"]
    assert target["name"] not in [p["name"] for p in people]
    again = client.post(f"/api/listings/{listing_id}/research").json["people"]
    assert target["name"] not in [p["name"] for p in again]


def test_a_name_with_its_company_removes_the_person(client, researched):
    target = researched["people"][0]
    listing = researched["listing"]
    body = {"identifier": target["name"], "company": listing["company"]}
    assert client.post("/api/opt-out", body).json == {"recorded": True}
    people = client.get(f"/api/listings/{listing['id']}").json["people"]
    assert target["name"] not in [p["name"] for p in people]


def test_a_name_without_a_company_is_refused_on_the_company_field(client, researched):
    target = researched["people"][0]
    reply = client.post("/api/opt-out", {"identifier": target["name"]})
    assert reply.status == 422
    error = reply.json["error"]
    assert set(error["fields"]) == {"company"}
    assert target["name"] not in reply.body.decode()
    listing_id = researched["listing"]["id"]
    people = client.get(f"/api/listings/{listing_id}").json["people"]
    assert target["name"] in [p["name"] for p in people]


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({}, "identifier"),
        ({"identifier": "   "}, "identifier"),
        ({"identifier": 7}, "identifier"),
        ({"identifier": "a@b.example.test", "company": 3}, "company"),
    ],
)
def test_malformed_requests_name_the_field(client, body, field):
    reply = client.post("/api/opt-out", body)
    assert reply.status == 422
    assert set(reply.json["error"]["fields"]) == {field}


def test_a_body_that_is_not_an_object_is_refused(client):
    assert client.post("/api/opt-out", ["a@b.example.test"]).status == 422


def test_only_post_is_allowed(client):
    assert client.get("/api/opt-out").status == 405


def test_real_stages_need_the_suppression_key(start, tmp_path, monkeypatch):
    monkeypatch.delenv("MEDICI_SUPPRESSION_KEY", raising=False)
    client = start(load_stages(tmp_path / "medici.db"))
    reply = client.post("/api/opt-out", {"identifier": "morgan.vale@quillfeather.example.test"})
    assert reply.status == 503
    assert reply.json["error"]["code"] == "key_needed"
    assert b"morgan.vale" not in reply.body


def test_real_stages_record_a_keyed_hash_only(start, tmp_path, monkeypatch):
    from medici.optout.service import PersonKey, is_person_suppressed

    monkeypatch.setenv("MEDICI_SUPPRESSION_KEY", KEY)
    stages = load_stages(tmp_path / "medici.db")
    client = start(stages)
    address = "morgan.vale@quillfeather.example.test"
    assert client.post("/api/opt-out", {"identifier": address}).json == {"recorded": True}
    with stages.connect() as conn:
        assert is_person_suppressed(conn, PersonKey(email=address), key=KEY.encode())
        stored = [tuple(row) for row in conn.execute("SELECT * FROM suppressions")]
    assert stored
    assert all("morgan" not in str(value) for row in stored for value in row)
