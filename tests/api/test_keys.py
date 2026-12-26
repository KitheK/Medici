"""Keys over the API: every state, and no part of a key in any answer or line of output."""

from __future__ import annotations

import sqlite3
from dataclasses import replace

import pytest

from medici.api.stages import load_stages
from medici.settings import keys

pytestmark = pytest.mark.integration

VALUE = "invented-key-value-0002"


@pytest.fixture
def real(start, tmp_path, monkeypatch):
    monkeypatch.setenv("MEDICI_KEYS_DIR", str(tmp_path / "keys"))
    for name in ("ANTHROPIC_API_KEY", "MEDICI_LOGO_KEY", "MEDICI_SUPPRESSION_KEY"):
        monkeypatch.delenv(name, raising=False)
    return start(replace(load_stages(tmp_path / "medici.db"), refresh=None))


def states(client):
    return {
        key["name"]: (key["state"], key["from"]) for key in client.get("/api/keys").json["keys"]
    }


def code(reply):
    return reply.status, reply.json["error"]["code"]


def test_a_key_is_added_and_removed(real):
    none = ("not_set", None)
    assert states(real) == dict.fromkeys(
        ("anthropic", "openai", "gemini", "logos", "opt_outs"), none
    )
    reply = real.put("/api/keys/logos", {"value": VALUE})
    assert (reply.status, reply.json) == (
        200,
        {"key": {"name": "logos", "state": "set", "from": "medici"}},
    )
    assert states(real)["logos"] == ("set", "medici")
    assert real.post("/api/keys/logos/delete").json["key"]["state"] == "not_set"


@pytest.mark.privacy
def test_no_answer_output_or_database_holds_a_key(real, monkeypatch, tmp_path, capfd):
    monkeypatch.setattr(keys, "get_status", lambda _url, _headers: 401)
    replies = [
        real.put("/api/keys/logos", {"value": VALUE}),
        real.put("/api/keys/logos", {"value": VALUE + " " + VALUE}),
        real.put("/api/keys/opt_outs", {"value": VALUE}),
        real.put("/api/keys/unknown", {"value": VALUE}),
        real.put("/api/keys/logos", {"other": VALUE}),
        real.put("/api/keys/logos", [VALUE]),
        real.post("/api/keys/logos/test"),
        real.post("/api/keys/opt_outs/create"),
        real.get("/api/keys"),
    ]
    made = keys.stored("opt_outs")
    shown = b"".join(reply.body for reply in replies).decode() + "".join(capfd.readouterr())
    for database in tmp_path.glob("medici.db*"):
        shown += database.read_bytes().decode("latin-1")
    for secret in (VALUE, made):
        assert all(secret[i : i + 8] not in shown for i in range(len(secret) - 7))
    assert [reply.status for reply in replies] == [200, 422, 409, 404, 422, 422, 200, 200, 200]
    assert replies[6].json == {"result": "refused"}


def test_an_opt_out_key_made_here_works_without_a_restart(real):
    person = {"name": "Dorian Pellwick", "company": "Brightloom Robotics"}
    assert code(real.post("/api/opt-out", person)) == (503, "key_needed")
    assert real.post("/api/keys/opt_outs/create").json["key"]["state"] == "set"
    assert real.post("/api/opt-out", person).status == 200
    assert code(real.post("/api/keys/opt_outs/create")) == (409, "already_set")
    assert code(real.post("/api/keys/opt_outs/delete")) == (409, "fixed")


def test_a_lost_opt_out_key_is_named_and_not_replaced(real, tmp_path):
    real.get("/api/keys")
    with sqlite3.connect(tmp_path / "medici.db") as conn:
        conn.execute("INSERT INTO suppressions VALUES ('0' || hex(randomblob(8)), '2026-12-01')")
    conn.close()
    assert states(real)["opt_outs"] == ("lost", None)
    assert code(real.post("/api/keys/opt_outs/create")) == (409, "lost")


def test_a_key_that_cannot_be_saved_says_so(real, tmp_path):
    (tmp_path / "keys").write_text("a file where the folder should be")
    assert code(real.put("/api/keys/logos", {"value": VALUE})) == (500, "not_saved")
