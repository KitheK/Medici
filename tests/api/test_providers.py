"""The choice of provider over the API, and every stage using it with no restart (E17-4)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from medici.api.schemas import ApiError
from medici.api.stages import load_stages
from medici.discovery import SearchAnswer
from medici.fetch import Fetcher
from medici.model.client import ModelError
from medici.resume.prompt.generate import facts_to_resume_document
from medici.settings import choice, keys
from tests.drafts.draft_samples import FACTS, POSTING, answer

pytestmark = pytest.mark.integration

KEYS = {name: f"invented-{name}-key-0001" for name in ("anthropic", "openai", "gemini")}
SETTINGS = (
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "MEDICI_SUPPRESSION_KEY",
    "MEDICI_MODEL_PROVIDER",
    "MEDICI_SEARCH_PROVIDER",
    "MEDICI_MODEL",
)
PATH = "/api/providers"
DATED = replace(FACTS, projects=())  # a resume entry needs its dates


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDICI_KEYS_DIR", str(tmp_path / "keys"))
    for name in SETTINGS:
        monkeypatch.delenv(name, raising=False)
    return tmp_path


@pytest.fixture
def stages(folder):
    return replace(load_stages(folder / "medici.db"), refresh=None)


@pytest.fixture
def real(start, stages):
    return start(stages)


@pytest.fixture
def services(monkeypatch):
    """Every provider's clients, replaced. Records which one was asked, and with whose key.
    The company's website is not looked for."""
    monkeypatch.setattr("medici.research.website.find_website", lambda _raw: None)
    asked: list[tuple[str, str]] = []
    state = {"answer": answer(), "search_fails": None}

    def load(where):
        class Client:
            def __init__(self, *, api_key, model=None):  # noqa: ARG002
                self.key = api_key

            def complete_json(self, prompt, schema):  # noqa: ARG002
                asked.append((where.partition(":")[2], self.key))
                return state["answer"]

            def search(self, prompt, *, max_searches):  # noqa: ARG002
                asked.append((where.partition(":")[2], self.key))
                if state["search_fails"]:
                    raise ModelError(state["search_fails"])
                return SearchAnswer("NOBODY", (), 1)

        return Client

    monkeypatch.setattr("medici.model.providers._load", load)
    monkeypatch.setattr(
        Fetcher, "get", lambda *_a: (_ for _ in ()).throw(OSError("no web in tests"))
    )
    return asked, state


def choose(client, writing, search, agreed=()):
    return client.put(PATH, {"writing": writing, "search": search, "agreed": list(agreed)})


def add_job(client, **more):
    job = {
        "company": "Brightloom Robotics",
        "title": "Intern",
        "url": "https://jobs.example.test/7",
    }
    return client.post("/api/listings", {**job, **more}).json["listing"]["id"]


def error(reply):
    return reply.status, reply.json["error"]["code"]


def test_the_answer_has_the_agreed_shape(real):
    reply = real.get(PATH)
    assert reply.status == 200
    data = reply.json
    assert (data["writing"], data["search"], data["from"]) == ("anthropic", "anthropic", "medici")
    assert set(data) == {"providers", "writing", "search", "from"}
    rows = {row["name"]: row for row in data["providers"]}
    assert list(rows) == ["anthropic", "openai", "gemini"]
    assert rows["openai"] == {
        "name": "openai",
        "label": "OpenAI",
        "key": "not_set",
        "can_search": True,
        "model": "gpt-6-luna",
        "agreement": None,
        "agreed": False,
    }
    assert rows["gemini"]["can_search"] is False
    assert "free tier" in rows["gemini"]["agreement"]


def test_a_provider_without_a_key_can_be_chosen_and_the_answer_says_so(real):
    reply = choose(real, "openai", None)
    assert (reply.status, reply.json["writing"], reply.json["search"]) == (200, "openai", None)
    assert reply.json["providers"][1]["key"] == "not_set"
    real.put("/api/keys/openai", {"value": KEYS["openai"]})
    assert real.get(PATH).json["providers"][1]["key"] == "set"


def test_gemini_needs_the_agreement_once(real):
    assert error(choose(real, "gemini", None)) == (409, "agreement_needed")
    assert real.get(PATH).json["writing"] == "anthropic"
    reply = choose(real, "gemini", "openai", ["gemini"])
    assert (reply.status, reply.json["providers"][2]["agreed"]) == (200, True)
    choose(real, "openai", None)
    assert choose(real, "gemini", None).status == 200


@pytest.mark.parametrize(
    "body",
    [
        [],
        {},
        {"writing": "openai", "search": None},
        {"writing": "openai", "search": None, "agreed": "gemini"},
        {"writing": "local", "search": None, "agreed": []},
        {"writing": "openai", "search": "gemini", "agreed": ["gemini"]},
        {"writing": ["openai"], "search": None, "agreed": []},
        {"writing": "openai", "search": {}, "agreed": [{}]},
        {"writing": "openai", "search": None, "agreed": [], "key": "x"},
    ],
)
def test_anything_else_is_invalid_and_changes_nothing(real, body):
    assert error(real.put(PATH, body)) == (422, "invalid")
    assert real.get(PATH).json["writing"] == "anthropic"


def test_only_the_page_may_change_it(real):
    body = b'{"writing": "openai", "search": null, "agreed": []}'
    kind = {"Content-Type": "application/json"}
    assert real.raw("PUT", PATH, body, kind).status == 403
    assert real.raw("PUT", PATH, body, {**kind, "Origin": "https://evil.example"}).status == 403
    assert real.raw("PUT", PATH, body, {"Origin": real.origin}).status == 415
    assert real.get(PATH, Host="evil.example").status == 403


@pytest.mark.privacy
def test_no_answer_holds_a_key_or_a_name_the_terminal_got_wrong(real, monkeypatch, capfd):
    for name, value in KEYS.items():
        keys.save(name, value)
    replies = [real.get(PATH), choose(real, "gemini", "openai", ["gemini", KEYS["gemini"]])]
    monkeypatch.setenv("MEDICI_MODEL_PROVIDER", KEYS["openai"])
    monkeypatch.setenv("MEDICI_SEARCH_PROVIDER", KEYS["anthropic"])
    replies += [real.get(PATH), choose(real, KEYS["gemini"], None), real.get("/api/profile")]
    listing = add_job(real)
    replies.append(real.post(f"/api/listings/{listing}/research"))
    shown = b"".join(reply.body for reply in replies).decode() + "".join(capfd.readouterr())
    assert not any(value in shown for value in KEYS.values())
    data = replies[2].json
    assert (data["writing"], data["search"], data["from"]) == ("unknown", "unknown", "terminal")


def test_a_folder_that_cannot_be_written_says_so(real, folder):
    (folder / "keys").write_text("a file where the folder should be")
    assert error(choose(real, "openai", None)) == (500, "not_saved")


def test_delete_everything_forgets_the_choice(real):
    choose(real, "gemini", None, ["gemini"])
    assert real.post("/api/data/delete", {"what": "everything"}).status == 200
    assert choice.current() == choice.Choice("anthropic", "anthropic")


# --- every stage -------------------------------------------------------------------------------


def test_research_searches_with_the_chosen_provider_with_no_restart(real, services):
    asked, _state = services
    real.post("/api/keys/opt_outs/create")
    path = f"/api/listings/{add_job(real)}/research"
    refused = real.post(path).json["error"]
    assert "add your Anthropic key" in refused["message"]
    assert refused["fields"] == {"anthropic": "Add your Anthropic key"}

    choose(real, "openai", "openai")
    refused = real.post(path).json["error"]
    assert "add your OpenAI key" in refused["message"]
    assert "Anthropic" not in refused["message"]
    real.put("/api/keys/openai", {"value": KEYS["openai"]})
    assert real.post(path).status == 200
    real.put("/api/keys/anthropic", {"value": KEYS["anthropic"]})
    choose(real, "openai", "anthropic")
    assert real.post(path).status == 200
    assert asked == [
        ("OpenAISearchClient", KEYS["openai"]),
        ("AnthropicSearchClient", KEYS["anthropic"]),
    ]


def test_with_nowhere_to_look_the_role_says_why_and_not_nobody_found(real, services):
    asked, _state = services
    real.post("/api/keys/opt_outs/create")
    real.put("/api/keys/gemini", {"value": KEYS["gemini"]})
    choose(real, "gemini", None, ["gemini"])
    reply = real.post(f"/api/listings/{add_job(real)}/research")
    assert error(reply) == (409, "no_web_search")
    message = reply.json["error"]["message"]
    assert "gives no company website" in message
    assert "No web search is chosen. Add an Anthropic or OpenAI key to search the web" in message
    assert asked == []


def test_a_site_that_names_nobody_is_told_apart_when_nothing_else_was_searched(
    real, stages, services, monkeypatch
):
    asked, _state = services
    real.post("/api/keys/opt_outs/create")
    real.put("/api/keys/openai", {"value": KEYS["openai"]})
    choose(real, "openai", None)
    listing = add_job(real)
    with stages.connect() as conn, conn:
        conn.execute("UPDATE listings SET company_domain = 'brightloom.example.test'")
    reply = real.post(f"/api/listings/{listing}/research")
    assert error(reply) == (409, "no_web_search")
    assert "own site names nobody" in reply.json["error"]["message"]
    assert "or Medici could not read it" in reply.json["error"]["message"]  # it could not here
    assert asked == []


def test_what_the_search_says_went_wrong_reaches_the_user(real, services):
    _asked, state = services
    state["search_fails"] = "OpenAI returned no text from the pages it found"
    real.post("/api/keys/opt_outs/create")
    real.put("/api/keys/openai", {"value": KEYS["openai"]})
    choose(real, "openai", "openai")
    reply = real.post(f"/api/listings/{add_job(real)}/research")
    assert error(reply) == (502, "search_failed")
    assert state["search_fails"] in reply.json["error"]["message"]


@pytest.mark.parametrize(
    ("name", "client"),
    [
        ("anthropic", "AnthropicModelClient"),
        ("openai", "OpenAIClient"),
        ("gemini", "GeminiClient"),
    ],
)
def test_writing_and_reading_use_the_chosen_provider(real, stages, services, name, client):
    asked, state = services
    # A choice and a key made in the page, after the stages were loaded.
    choose(real, name, None, ["gemini"])
    with pytest.raises(ApiError) as refused:
        stages.draft_email(POSTING, "Tamsin Rook", "University Recruiter", FACTS)
    assert refused.value.code == "model_not_set_up"
    assert list(refused.value.fields) == [name]
    real.put(f"/api/keys/{name}", {"value": KEYS[name]})

    assert stages.draft_email(POSTING, "Tamsin Rook", "University Recruiter", FACTS).subject
    state["answer"] = facts_to_resume_document(DATED).to_dict()
    assert stages.draft_resume(DATED, "Intern").skills == FACTS.tools
    state["answer"] = {
        "company": "Quillmark", "domain": "", "title": "Intern", "team_text": "",
        "named_contact": "",
    }  # fmt: skip
    assert stages.parse_posting("Intern at Quillmark").company == "Quillmark"
    text = {"text": "Quillmark, Intern, 2026", "name": "Wren Ashe", "send": True}
    empty = dict.fromkeys(
        ("languages", "frameworks", "tools", "other", "certificates", "spoken"), []
    )
    state["answer"] = {"education": [], "experience": [], "projects": [], "skills": empty}
    assert real.post("/api/profile/suggest", text).status == 200
    assert set(asked) == {(client, KEYS[name])} and len(asked) >= 4


def test_the_demo_has_its_own_choice(client, folder):
    assert choose(client, "openai", None).json["writing"] == "openai"
    assert client.get("/api/profile").json["ready"][1]["missing"][0]["field"] == "openai"
    assert error(choose(client, "gemini", None)) == (409, "agreement_needed")
    assert error(choose(client, "gemini", "gemini", ["gemini"])) == (422, "invalid")
    assert choose(client, "gemini", "openai", ["gemini"]).json["providers"][2]["agreed"] is True
    client.post("/api/data/delete", {"what": "everything"})
    assert client.get(PATH).json["writing"] == "anthropic"
    assert not (folder / "keys").exists()
