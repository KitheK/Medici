"""A missing key is named. "Try again" would send the user round in circles."""

from __future__ import annotations

import sqlite3
from dataclasses import replace

import pytest

from medici.api.stages import load_stages
from medici.fetch import Fetcher
from medici.model.client import ModelError

pytestmark = pytest.mark.integration

OPT_OUT_KEY = "k" * 40
MODEL_KEY = "not-a-real-model-key"
SETTINGS = (
    "MEDICI_SUPPRESSION_KEY",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "MEDICI_MODEL_PROVIDER",
    "MEDICI_SEARCH_PROVIDER",
    "MEDICI_MODEL",
    "MEDICI_LOCAL_MODEL_API_KEY",
    "MEDICI_LOCAL_BASE_URL",
)
JOB = {
    "company": "Brightloom Robotics",
    "title": "Reliability intern",
    "url": "https://brightloom.example.test/jobs/7",
}


@pytest.fixture
def real(start, tmp_path, monkeypatch):
    """The real stages on an empty database, with no settings and no way to reach the web."""
    for name in SETTINGS:
        monkeypatch.delenv(name, raising=False)

    def no_web(*_args, **_kwargs):
        raise AssertionError("research fetched a page before checking the settings")

    monkeypatch.setattr(Fetcher, "get", no_web)
    # A server with the real refresh would start reading the live lists as it opens.
    client = start(replace(load_stages(tmp_path / "medici.db"), refresh=None))
    added = client.post("/api/listings", JOB)
    assert added.status == 201, added.body
    return client, added.json["listing"]["id"]


def _research(real):
    client, listing_id = real
    return client.post(f"/api/listings/{listing_id}/research")


ADD_KEY = "Under Keys in your profile, add your Anthropic key."
MAKE_KEY = "Under Keys in your profile, create the opt-out key."
ANTHROPIC = {"anthropic": "Add your Anthropic key"}
OPT_OUTS = {"opt_outs": "Create the opt-out key"}
RESTART = "Set this where you start Medici, then start it again."


@pytest.mark.parametrize(
    ("given", "named", "fields"),
    [
        (
            {},
            "Under Keys in your profile, add your Anthropic key and create the opt-out key.",
            {**ANTHROPIC, **OPT_OUTS},
        ),
        ({"ANTHROPIC_API_KEY": MODEL_KEY}, MAKE_KEY, OPT_OUTS),
        ({"MEDICI_SUPPRESSION_KEY": OPT_OUT_KEY}, ADD_KEY, ANTHROPIC),
        (
            {"MEDICI_SUPPRESSION_KEY": "too-short", "ANTHROPIC_API_KEY": MODEL_KEY},
            f"MEDICI_SUPPRESSION_KEY is too short: it must be at least 32 bytes. {RESTART}",
            {},
        ),
        (
            {"MEDICI_SUPPRESSION_KEY": "too-short"},
            f"{ADD_KEY} MEDICI_SUPPRESSION_KEY is too short: it must be at least 32 bytes."
            f" {RESTART}",
            ANTHROPIC,
        ),
        (
            {
                "MEDICI_SUPPRESSION_KEY": OPT_OUT_KEY,
                "MEDICI_MODEL_PROVIDER": "openai",
                "MEDICI_SEARCH_PROVIDER": "anthropic",
            },
            "Under Keys in your profile, add your OpenAI key and add your Anthropic key.",
            {"openai": "Add your OpenAI key", **ANTHROPIC},
        ),
        (
            {"MEDICI_SUPPRESSION_KEY": OPT_OUT_KEY, "MEDICI_MODEL_PROVIDER": "gemini"},
            "Under Keys in your profile, accept the note on Gemini.",
            {"writing": "Accept the note on Gemini"},
        ),
        (
            {
                "MEDICI_SUPPRESSION_KEY": OPT_OUT_KEY,
                "ANTHROPIC_API_KEY": MODEL_KEY,
                "MEDICI_SEARCH_PROVIDER": "gemini",
            },
            f"MEDICI_SEARCH_PROVIDER must be one of: anthropic, openai, none. {RESTART}",
            {},
        ),
    ],
    ids=[
        "nothing-set",
        "no-opt-out-key",
        "no-model-key",
        "short-opt-out-key",
        "short-and-missing",
        "two-providers",
        "no-agreement",
        "cannot-search",
    ],
)
def test_research_says_how_to_fix_each_thing_it_needs(
    real, monkeypatch, capfd, given, named, fields
):
    """A key is added in the app; what was set in the terminal is corrected there."""
    for name, value in given.items():
        monkeypatch.setenv(name, value)
    reply = _research(real)
    assert reply.status == 503
    assert reply.json["error"] == {
        "code": "not_set_up",
        "message": f"Finding contacts is not set up. {named} Nothing was looked up.",
        **({"fields": fields} if fields else {}),
    }
    shown = reply.body.decode() + "".join(capfd.readouterr())
    for value in given.values():
        if value not in ("openai", "anthropic", "gemini"):
            assert value not in shown  # a key's value is never shown or logged


def test_research_can_be_started_again_after_a_missing_setting(real):
    """The refusal does not leave the listing marked as running."""
    assert [_research(real).status, _research(real).status] == [503, 503]


def test_with_every_setting_research_starts(real, monkeypatch):
    monkeypatch.setenv("MEDICI_SUPPRESSION_KEY", OPT_OUT_KEY)
    monkeypatch.setenv("ANTHROPIC_API_KEY", MODEL_KEY)
    started = []

    def tools(_conn, posting):
        started.append(posting.company)
        raise ModelError("stopped by the test")

    monkeypatch.setattr("medici.research.run.tools_from_env", tools)
    assert _research(real).json["error"]["code"] == "model_failed"
    assert started == [JOB["company"]]


def test_an_opt_out_points_to_the_key_it_needs(real):
    client, _listing_id = real
    reply = client.post("/api/opt-out", {"name": "Dorian Pellwick", "company": "Brightloom"})
    assert (reply.status, reply.json["error"]["code"]) == (503, "key_needed")
    assert reply.json["error"]["message"] == f"{MAKE_KEY} Nothing was recorded."


def test_a_lost_opt_out_key_is_never_answered_with_make_a_new_one(real, tmp_path):
    client, _listing_id = real
    with sqlite3.connect(tmp_path / "medici.db") as conn:
        conn.execute("INSERT INTO suppressions VALUES ('0' || hex(randomblob(8)), '2026-12-01')")
    conn.close()
    message = _research(real).json["error"]["message"]
    assert "put the lost opt-out key back" in message
    assert "create" not in message


def test_a_draft_points_to_the_key_it_needs(real, monkeypatch):
    from medici.api.schemas import ApiError
    from medici.api.stages import _model_client

    with pytest.raises(ApiError) as refused:
        _model_client()
    assert (refused.value.status, refused.value.code) == (503, "model_not_set_up")
    assert refused.value.message == f"The model is not set up. {ADD_KEY}"
