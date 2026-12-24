"""The profile over the API, on a real database in a temporary folder."""

from __future__ import annotations

import json
import threading
from dataclasses import replace

import pytest

from medici.api.stages import load_stages
from medici.listings.models import ListingPerson
from medici.listings.store import save_people
from medici.model.fake import FakeModelClient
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


PASTED = """WREN TALBOT-ASHE
wren@example.test | (555) 010-0222 | github.com/wrencodes
Oakmoss Labs, Developer Intern, May 2026 - Present
- Built a Python job that checks invoices"""


def suggest(client, text, name="", send=False):
    return client.post("/api/profile/suggest", {"text": text, "name": name, "send": send})


@pytest.fixture
def model(monkeypatch):
    """The answer of a model that also makes something up."""
    job = {"name": "Oakmoss Labs", "title": "Chief Officer", "location": "", "start": "May 2026"}
    job |= {"end": "Present", "bullets": ["Built a Python job that checks invoices"]}
    skills = dict.fromkeys(("languages", "frameworks", "tools", "other"), [])
    answer = {"education": [], "experience": [job], "projects": []}
    answer["skills"] = {**skills, "certificates": [], "spoken": []}
    fake = FakeModelClient([answer])
    monkeypatch.setattr("medici.model.config.client_from_env", lambda: fake)
    return fake


@pytest.mark.privacy
def test_a_resume_is_shown_cleaned_and_only_that_text_reaches_the_model(real, model, caplog):
    put(real, "about", section("about"), 0)
    shown = suggest(real, PASTED).json["will_send"]
    assert model.prompts == []
    for private in ("wren", "talbot", "ashe", "010", "github", "@"):
        assert private not in shown.lower()

    refused = suggest(real, PASTED, send=True)
    assert (refused.status, refused.json["error"]["code"]) == (422, "not_cleaned")
    assert model.prompts == []

    before = real.get("/api/profile").json
    reply = suggest(real, shown, send=True)
    assert (reply.status, reply.json["dropped"]) == (200, 1)
    [found] = reply.json["suggestions"]
    assert (found["section"], found["value"]["title"]) == ("experience", "")
    assert found["from"] == "Oakmoss Labs, Developer Intern, May 2026 - Present"
    assert len(model.prompts) == 1 and shown in model.prompts[0]
    assert "wren" not in model.prompts[0].lower()
    assert real.get("/api/profile").json == before  # a suggestion saves nothing
    assert "Oakmoss" not in caplog.text
    # What is suggested can be saved as it is.
    assert put(real, "experience", [found["value"]], before["version"]).status == 200


def test_a_name_is_needed_and_the_one_in_the_profile_always_counts(real, model):
    reply = suggest(real, PASTED)
    assert (reply.status, list(reply.json["error"]["fields"])) == (422, ["name"])
    put(real, "about", section("about"), 0)
    reply = suggest(real, PASTED, "Someone Else", send=True)
    assert (reply.status, model.prompts) == (422, [])


def test_a_missing_key_is_said_when_the_text_would_be_sent(real):
    shown = suggest(real, PASTED, "Wren Talbot-Ashe").json["will_send"]
    reply = suggest(real, shown, "Wren Talbot-Ashe", send=True)
    assert (reply.status, reply.json["error"]["code"]) == (503, "model_not_set_up")


@pytest.mark.parametrize(
    "body",
    [
        [],
        {"text": "x"},
        {"text": "x", "name": "Wren Ashe", "send": 1},
        {"text": 1, "name": "Wren Ashe", "send": False},
        {"text": " \n ", "name": "Wren Ashe", "send": False},
        {"text": "x" * 10_001, "name": "Wren Ashe", "send": False},
    ],
)
def test_a_resume_in_the_wrong_shape_is_refused(real, body):
    assert real.post("/api/profile/suggest", body).status == 422


def test_a_refused_value_names_the_field(real):
    links = [f"https://{n}.example.test" for n in range(4)]
    reply = put(real, "about", {**section("about"), "links": links}, 0)
    assert (reply.status, reply.json["error"]["code"]) == (422, "invalid")
    assert reply.json["error"]["fields"] == {"about.links": "Up to 3 links"}


def test_an_email_ends_the_way_the_user_chose(start, tmp_path, monkeypatch):
    model = FakeModelClient([{"subject": "Question", "message": "May I ask about the team?"}] * 2)
    monkeypatch.setattr("medici.api.stages._model_client", lambda: model)
    monkeypatch.setattr("medici.drafts.email.check_draft", lambda *_a, **_k: [])
    stages = replace(load_stages(tmp_path / "medici.db"), refresh=None, research=_one_person)
    client = start(stages)
    fill(client)
    job = {"company": "Brightloom", "title": "Intern", "url": "https://jobs.example.test/1"}
    listing = client.post("/api/listings", job).json["listing"]["id"]
    person = client.post(f"/api/listings/{listing}/research").json["people"][0]
    path = f"/api/listings/{listing}/drafts/email"

    def ending():
        reply = client.post(path, {"person_id": person["id"], "replace": True})
        return reply.json["draft"]["content"]["body"].split("\n\n")[-1]

    name = SECTIONS["about"]["name"]
    assert ending() == f"{SECTIONS['preferences']['sign_off']}\n{name}"
    version = client.get("/api/profile").json["version"]
    put(client, "preferences", {**section("preferences"), "sign_off": ""}, version)
    assert ending() == f"Thanks,\n{name}"
    prompts = json.dumps(model.prompts)
    assert name not in prompts and SECTIONS["preferences"]["sign_off"] not in prompts


def _one_person(conn, listing_id, *, now):
    person = ListingPerson(
        id=None,
        name="Dorian Pellwick",
        role_text="Campus recruiter",
        label="recruiter",
        confidence="high",
        source_url="https://brightloom.example.test/team",
        excerpt="Dorian Pellwick, Campus recruiter, Brightloom",
        company_confirmed=True,
        email=None,
        email_alternate=None,
        email_sources=(),
        no_guess_reason="No domain.",
    )
    save_people(conn, listing_id, [person], now=now)


@pytest.mark.parametrize(
    "body", [[], {}, {"value": []}, {"version": "0", "value": []}, {"version": True, "value": []}]
)
def test_a_save_must_say_its_version(real, body):
    assert real.put("/api/profile/projects", body).status == 422


def test_an_unknown_section_is_not_found(real):
    assert put(real, "gender", "x", 0).status == 404


def test_the_preview_waits_for_its_own_issue(real):
    for reply in (real.get("/api/profile/preview.pdf"),):
        assert (reply.status, reply.json["error"]["code"]) == (503, "not_available")
