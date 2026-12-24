"""The profile over the API, on a real database in a temporary folder."""

from __future__ import annotations

import threading
from dataclasses import replace

import pytest

from medici.api.stages import load_stages
from tests.profile.profile_samples import SECTIONS, section

pytestmark = pytest.mark.integration

KEYS = {"version", *SECTIONS, "ready"}


@pytest.fixture
def real(start, tmp_path, monkeypatch):
    monkeypatch.setenv("MEDICI_KEYS_DIR", str(tmp_path / "keys"))
    for name in ("ANTHROPIC_API_KEY", "MEDICI_SUPPRESSION_KEY", "MEDICI_SUPPRESSION_KEY_FILE"):
        monkeypatch.delenv(name, raising=False)
    return start(replace(load_stages(tmp_path / "medici.db"), refresh=None))


def put(client, name, value, version):
    return client.put(f"/api/profile/{name}", {"version": version, "value": value})


def fill(client):
    for version, name in enumerate(SECTIONS):
        assert put(client, name, section(name), version).status == 200
    return client.get("/api/profile").json


def test_it_works_with_nothing_saved(real):
    reply = real.get("/api/profile")
    assert (reply.status, reply.json["version"], set(reply.json)) == (200, 0, KEYS)
    people = reply.json["ready"][0]
    assert people["for"] == "people"
    assert [(n["section"], n["field"]) for n in people["missing"]] == [
        ("keys", "anthropic"),
        ("keys", "opt_outs"),
    ]


def test_each_section_saves_alone_and_answers_with_the_whole_profile(real):
    reply = put(real, "projects", section("projects"), 0)
    assert (reply.status, reply.json["version"], set(reply.json)) == (200, 1, KEYS)
    assert reply.json["projects"] == SECTIONS["projects"]
    assert reply.json["education"] == []
    done = fill_rest(real)
    assert {name: done[name] for name in SECTIONS} == SECTIONS


def fill_rest(client):
    for name in SECTIONS:
        if name != "projects":
            version = client.get("/api/profile").json["version"]
            assert put(client, name, section(name), version).status == 200
    return client.get("/api/profile").json


def test_a_save_from_an_old_version_is_refused(real):
    before = fill(real)
    reply = put(real, "projects", [], before["version"] - 1)
    assert (reply.status, reply.json["error"]["code"]) == (409, "changed_elsewhere")
    assert real.get("/api/profile").json == before


def test_of_requests_at_the_same_time_only_one_saves(real):
    start, statuses = threading.Barrier(6), []

    def save(n):
        start.wait(10)
        statuses.append(put(real, "about", {**section("about"), "city": f"Town {n}"}, 0).status)

    threads = [threading.Thread(target=save, args=(n,)) for n in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert sorted(statuses) == [200, 409, 409, 409, 409, 409]
    assert real.get("/api/profile").json["version"] == 1


def test_a_key_added_in_the_page_changes_what_is_ready(real):
    fill(real)
    real.put("/api/keys/anthropic", {"value": "invented-key-value-0005"})
    real.post("/api/keys/opt_outs/create")
    reply = real.get("/api/profile")
    assert reply.json["ready"] == [
        {"for": name, "missing": []} for name in ("people", "emails", "resume")
    ]
    assert b"invented-key" not in reply.body


def test_a_refused_value_names_the_field(real):
    links = [f"https://{n}.example.test" for n in range(4)]
    reply = put(real, "about", {**section("about"), "links": links}, 0)
    assert (reply.status, reply.json["error"]["code"]) == (422, "invalid")
    assert reply.json["error"]["fields"] == {"about.links": "Up to 3 links"}


@pytest.mark.parametrize(
    "body", [[], {}, {"value": []}, {"version": "0", "value": []}, {"version": True, "value": []}]
)
def test_a_save_must_say_its_version(real, body):
    assert real.put("/api/profile/projects", body).status == 422


def test_an_unknown_section_is_not_found(real):
    assert put(real, "gender", "x", 0).status == 404


def test_the_first_facts_form_still_works_beside_it(real):
    version = fill(real)["version"]
    facts = {
        "employers": [
            {"name": "Oakmoss Labs", "title": "Developer Intern", "start": "May 2026"},
        ],
        "schools": [{"name": "Fernhill College", "degree": "BSc"}],
        "projects": [{"name": "Tidepool"}],
        "tools": ["Python"],
        "contact": {"name": "Wren Talbot-Ashe"},
    }
    assert real.put("/api/facts", facts).status == 200
    after = real.get("/api/profile").json
    assert after["version"] == version + 1
    assert after["education"][0]["degree"] == "BSc"
    assert after["education"][0]["awards"] == SECTIONS["education"][0]["awards"]
    assert after["projects"][0]["link"] == SECTIONS["projects"][0]["link"]
    assert after["about"]["city"] == "Marrowgate"
    assert after["skills"]["certificates"] == SECTIONS["skills"]["certificates"]
    assert after["preferences"] == SECTIONS["preferences"]


def test_preview_and_suggest_wait_for_their_own_issues(real):
    for reply in (real.get("/api/profile/preview.pdf"), real.post("/api/profile/suggest", {})):
        assert (reply.status, reply.json["error"]["code"]) == (503, "not_available")
