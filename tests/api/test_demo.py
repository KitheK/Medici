"""The demo: a profile that works, and nothing real behind it."""

from __future__ import annotations

import threading
from datetime import UTC, datetime

import pytest

from medici.api.demo import DemoDatabase, demo_stages
from medici.api.logos import _logos_for
from medici.api.service import Service
from medici.settings import keys, keystore

pytestmark = pytest.mark.integration

TYPED = "invented-key-value-0009"


def put(client, name, value, version):
    return client.put(f"/api/profile/{name}", {"version": version, "value": value})


def test_the_profile_is_filled_and_each_section_saves(client):
    profile = client.get("/api/profile").json
    assert profile["about"]["name"] and profile["education"][0]["awards"]
    assert all(use["missing"] == [] for use in profile["ready"])
    changed = {**profile["about"], "city": "Marrowgate"}
    reply = put(client, "about", changed, profile["version"])
    assert (reply.status, reply.json["about"]) == (200, changed)
    assert reply.json["education"] == profile["education"]
    assert put(client, "about", changed, profile["version"]).status == 409


def test_emails_end_the_way_the_preferences_say(client, researched):
    preferences = client.get("/api/profile").json["preferences"]
    put(client, "preferences", {**preferences, "sign_off": "Warmly,"}, 1)
    path = f"/api/listings/{researched['listing']['id']}/drafts/email"
    body = client.post(path, {"person_id": researched["people"][0]["id"]}).json["draft"]["content"]
    assert body["body"].endswith("Warmly,\nRowan Ellery-Marsh")


def test_many_threads_save_and_read_at_once(client):
    begin, statuses = threading.Barrier(12), []

    def save(n):
        about = {"name": f"Wren {n}", "email": "", "phone": "", "city": "", "links": []}
        begin.wait(10)
        statuses.append(put(client, "about", about, 1).status)

    def read(_n):
        begin.wait(10)
        for _ in range(10):
            statuses.append(client.get("/api/profile").status)

    threads = [threading.Thread(target=work, args=(n,)) for n in range(6) for work in (save, read)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert sorted(statuses) == [200] * 61 + [409] * 5
    assert client.get("/api/profile").json["version"] == 2


def test_two_demos_share_nothing_and_leave_no_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    first, second = DemoDatabase(None), DemoDatabase(None)
    with first.connect() as conn, conn:
        conn.execute("INSERT INTO user_profile VALUES (1, 5, '{}')")
    with second.connect() as conn:
        assert conn.execute("SELECT count(*) FROM user_profile").fetchone()[0] == 0
    with first.connect() as conn:
        assert conn.execute("SELECT version FROM user_profile").fetchone()[0] == 5
    assert list(tmp_path.iterdir()) == []


@pytest.mark.privacy
def test_the_demo_never_reads_changes_or_tests_a_real_key(start, monkeypatch, tmp_path, capfd):
    monkeypatch.setenv("MEDICI_KEYS_DIR", str(tmp_path))
    keys.save("anthropic", "invented-stored-key-0001")
    monkeypatch.setenv("MEDICI_LOGO_KEY", "invented-terminal-key-0001")
    before = {path.name: path.read_bytes() for path in tmp_path.iterdir()}

    def touched(*_args, **_kwargs):
        pytest.fail("the demo reached for a real key")

    for name in ("read", "write", "create", "delete"):
        monkeypatch.setattr(keystore.KeyStore, name, touched)
    for name in ("current", "stored", "in_terminal", "get_status"):
        monkeypatch.setattr(keys, name, touched)

    stages = demo_stages(delay=0)
    client = start(stages)
    states = {key["name"]: key["state"] for key in client.get("/api/keys").json["keys"]}
    assert states == {"anthropic": "set", "logos": "not_set", "opt_outs": "set"}
    replies = [
        client.put("/api/keys/logos", {"value": "demo-key"}),
        client.post("/api/keys/logos/test"),
        client.post("/api/keys/anthropic/test"),
        client.post("/api/keys/anthropic/delete"),
        client.post("/api/keys/opt_outs/create"),
        client.post("/api/keys/opt_outs/delete"),
        client.put("/api/keys/opt_outs", {"value": TYPED}),
        client.put("/api/keys/logos", {"value": TYPED}),
        client.get("/api/profile"),
        client.get("/api/listings/1/logo"),
    ]
    assert [r.status for r in replies] == [200, 409, 409, 200, 409, 409, 409, 422, 200, 404]
    assert "This is the demo" in replies[1].json["error"]["message"]
    assert "nothing was saved" in replies[7].json["error"]["message"]
    with pytest.raises(RuntimeError):  # so nothing in the demo can delete the real logos either
        _logos_for(Service(stages, clock=lambda: datetime.now(UTC)))
    people = replies[8].json["ready"][0]["missing"]
    assert [need["field"] for need in people] == ["anthropic"]
    # What was typed is kept nowhere: not in an answer, the output or the demo's own memory.
    shown = b"".join(reply.body for reply in replies).decode() + "".join(capfd.readouterr())
    assert TYPED not in shown + repr(vars(stages.keys))
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == before


@pytest.mark.privacy
def test_the_demo_cleans_a_pasted_resume_but_sends_it_nowhere(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", TYPED)
    monkeypatch.setattr(
        "medici.api.stages._model_client", lambda: pytest.fail("the demo reached for a real model")
    )
    body = {"text": "Wren Talbot\nPython", "name": "Wren Talbot", "send": False}
    shown = client.post("/api/profile/suggest", body).json["will_send"]
    assert "Wren" not in shown and "Python" in shown
    reply = client.post("/api/profile/suggest", {**body, "text": shown, "send": True})
    assert (reply.status, reply.json["error"]["code"]) == (409, "demo")
    assert "nothing was sent" in reply.json["error"]["message"]
