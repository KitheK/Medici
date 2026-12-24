"""A missing key is named. "Try again" would send the user round in circles."""

from __future__ import annotations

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
    "MEDICI_MODEL_PROVIDER",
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


@pytest.mark.parametrize(
    ("given", "named", "not_named"),
    [
        ({}, ["MEDICI_SUPPRESSION_KEY", "ANTHROPIC_API_KEY"], []),
        ({"ANTHROPIC_API_KEY": MODEL_KEY}, ["MEDICI_SUPPRESSION_KEY"], ["ANTHROPIC_API_KEY"]),
        ({"MEDICI_SUPPRESSION_KEY": OPT_OUT_KEY}, ["ANTHROPIC_API_KEY"], ["SUPPRESSION"]),
        (
            {"MEDICI_SUPPRESSION_KEY": "too-short", "ANTHROPIC_API_KEY": MODEL_KEY},
            ["MEDICI_SUPPRESSION_KEY", "at least 32 bytes"],
            ["ANTHROPIC_API_KEY"],
        ),
        (
            {
                "MEDICI_SUPPRESSION_KEY": OPT_OUT_KEY,
                "MEDICI_MODEL_PROVIDER": "local",
                "MEDICI_MODEL": "tiny",
                "MEDICI_LOCAL_MODEL_API_KEY": MODEL_KEY,
            },
            ["MEDICI_MODEL_PROVIDER"],
            ["ANTHROPIC_API_KEY"],
        ),
    ],
    ids=["nothing-set", "no-opt-out-key", "no-model-key", "short-opt-out-key", "no-web-search"],
)
def test_research_names_every_setting_it_needs(real, monkeypatch, capfd, given, named, not_named):
    for name, value in given.items():
        monkeypatch.setenv(name, value)
    reply = _research(real)
    assert reply.status == 503
    error = reply.json["error"]
    assert error["code"] == "not_set_up"
    for words in named:
        assert words in error["message"]
    for words in not_named:
        assert words not in error["message"]
    problems = error["message"].partition(": ")[2].partition(". Set this")[0].split("; ")
    assert len(problems) == len(set(problems)), "each problem is said once"
    assert "try again" not in error["message"].lower()
    shown = reply.body.decode() + "".join(capfd.readouterr())
    for value in given.values():
        if value not in ("local", "tiny"):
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


def test_drafts_and_opt_outs_name_their_missing_setting(real):
    client, _listing_id = real
    reply = client.post("/api/opt-out", {"name": "Dorian Pellwick", "company": "Brightloom"})
    assert (reply.status, reply.json["error"]["code"]) == (503, "key_needed")
    assert "MEDICI_SUPPRESSION_KEY" in reply.json["error"]["message"]
