"""Choosing a model client from settings (no real network)."""

from __future__ import annotations

import traceback
from dataclasses import replace
from unittest import mock

import pytest

from medici.model.anthropic_client import ANTHROPIC_URL, AnthropicModelClient
from medici.model.client import ModelError, TransportError
from medici.model.config import client_from_env
from medici.model.providers import IN_APP, PROVIDERS
from medici.settings import choice, keys

SCHEMA = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}
LOCAL = {
    "MEDICI_MODEL_PROVIDER": "local",
    "MEDICI_MODEL": "test-model",
    "MEDICI_LOCAL_MODEL_API_KEY": "local-key",
}


@pytest.fixture(autouse=True)
def sent(monkeypatch):
    """Record every request at the HTTP helper, and answer none of them."""
    requests: list[tuple[str, dict, dict]] = []

    def post(url, headers, body, *, provider):
        requests.append((url, headers, body))
        raise TransportError(f"{provider} HTTP 500")

    monkeypatch.setattr("medici.model.anthropic_client.default_post_json", post)
    monkeypatch.setattr("medici.model.openai_compatible_client.default_post_json", post)
    return requests


def _send(env: dict[str, str]) -> None:
    with pytest.raises(ModelError):
        client_from_env(env).complete_json("p", SCHEMA)


def test_only_the_providers_the_owner_approved_are_listed():
    assert set(PROVIDERS) == {"anthropic", "openai", "gemini", "local"}
    assert IN_APP == ("anthropic", "openai", "gemini")
    assert ANTHROPIC_URL.startswith(PROVIDERS["anthropic"].base_url + "/")
    for name in IN_APP:
        assert PROVIDERS[name].base_url.startswith("https://")


@pytest.fixture
def folder(monkeypatch, tmp_path):
    """An empty key folder, and nothing set in the terminal."""
    monkeypatch.setenv("MEDICI_KEYS_DIR", str(tmp_path / "keys"))
    for name in ("MEDICI_MODEL_PROVIDER", "MEDICI_SEARCH_PROVIDER", "MEDICI_MODEL"):
        monkeypatch.delenv(name, raising=False)
    for provider in PROVIDERS.values():
        monkeypatch.delenv(provider.key_variable, raising=False)


def test_the_provider_chosen_in_the_app_is_used_and_no_other(folder, sent):
    keys.save("anthropic", "invented-anthropic-key")
    choice.save("openai", "openai")
    with pytest.raises(ModelError, match="OPENAI_API_KEY is missing"):
        client_from_env()
    assert sent == []


def test_a_provider_with_conditions_needs_them_accepted_in_the_app(folder, sent, monkeypatch):
    monkeypatch.setenv("MEDICI_MODEL_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "invented-gemini-key")
    with pytest.raises(ModelError, match="needs your agreement"):
        client_from_env()
    assert sent == []


def test_a_provider_with_no_client_yet_is_a_plain_error(folder, monkeypatch):
    monkeypatch.setitem(
        PROVIDERS, "openai", replace(PROVIDERS["openai"], client="medici.model.not_there:Client")
    )
    keys.save("openai", "invented-openai-key")
    choice.save("openai", None)
    with pytest.raises(ModelError, match="cannot use that provider yet"):
        client_from_env()


def test_a_model_name_is_not_carried_over_to_another_provider(folder, monkeypatch):
    built = []
    monkeypatch.setattr("medici.model.providers._load", lambda _: lambda **k: built.append(k))
    for name in ("anthropic", "openai"):
        keys.save(name, "invented-stored-key")
    monkeypatch.setenv("MEDICI_MODEL", "claude-other")
    client_from_env()
    choice.save("openai", None)
    client_from_env()
    assert [one["model"] for one in built] == ["claude-other", "gpt-6-luna"]


@pytest.mark.parametrize("extra", [{}, {"MEDICI_MODEL_PROVIDER": "", "MEDICI_MODEL": ""}])
def test_only_the_anthropic_key_behaves_as_before(sent, monkeypatch, extra):
    _send({"ANTHROPIC_API_KEY": "a-key", **extra})
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key")
    with pytest.raises(ModelError):
        AnthropicModelClient.from_env().complete_json("p", SCHEMA)
    assert sent[0] == sent[1]
    assert sent[0][0] == "https://api.anthropic.com/v1/messages"
    assert sent[0][2]["model"] == "claude-haiku-5-5"


def test_reads_the_process_environment_by_default(sent):
    with mock.patch.dict("os.environ", LOCAL, clear=True):
        with pytest.raises(ModelError):
            client_from_env().complete_json("p", SCHEMA)
    assert sent[0][2]["model"] == "test-model"


def test_model_name_can_be_changed_for_anthropic(sent):
    _send({"ANTHROPIC_API_KEY": "a-key", "MEDICI_MODEL": "claude-other"})
    assert sent[0][2]["model"] == "claude-other"


def test_local_provider_uses_its_own_key_and_never_falls_back(sent):
    _send({**LOCAL, "ANTHROPIC_API_KEY": "a-key"})
    assert len(sent) == 1
    url, headers, body = sent[0]
    assert url == PROVIDERS["local"].base_url + "/chat/completions"
    assert "local-key" in headers["authorization"]
    assert "a-key" not in str(headers)
    assert body["model"] == "test-model"


@pytest.mark.parametrize(
    "url", ["http://localhost:1234/v1", "http://127.0.0.2:1/v1", "http://[::1]:8080/v1"]
)
def test_local_url_can_be_another_loopback_address(sent, url):
    _send({**LOCAL, "MEDICI_LOCAL_BASE_URL": url})
    assert sent[0][0] == url + "/chat/completions"


@pytest.mark.privacy
@pytest.mark.parametrize(
    "url",
    [
        "https://models.example.test/v1",
        "http://192.168.1.5:8080/v1",
        "http://0.0.0.0:8080/v1",
        "http://127.0.0.1.example.test/v1",
        "http://127.0.0.1@example.test/v1",
        "http://localhost@example.test/v1",
        "http://example.test#@127.0.0.1/v1",
        "http://127.0.0.1%2eexample.test/v1",
        "http://127.0.0.1:bad/v1",
        "http://127.0.0.1/v1?next=x",
        "http://127.0.0.1\n.example.test/v1",
        "http://[::1/v1",
        "file://localhost/v1",
        "127.0.0.1:8080/v1",
    ],
)
def test_local_url_that_is_not_loopback_is_refused(sent, url):
    with pytest.raises(ModelError) as exc_info:
        client_from_env({**LOCAL, "MEDICI_LOCAL_BASE_URL": url})
    assert url not in "".join(traceback.format_exception(exc_info.value))
    assert sent == []


@pytest.mark.privacy
def test_unapproved_provider_is_refused_without_repeating_the_value(sent):
    env = {**LOCAL, "ANTHROPIC_API_KEY": "a-key", "MEDICI_MODEL_PROVIDER": "pasted-secret"}
    with pytest.raises(ModelError) as exc_info:
        client_from_env(env)
    assert "pasted-secret" not in "".join(traceback.format_exception(exc_info.value))
    assert sent == []


@pytest.mark.parametrize(
    ("env", "names"),
    [
        ({}, "ANTHROPIC_API_KEY"),
        ({"ANTHROPIC_API_KEY": "  "}, "ANTHROPIC_API_KEY"),
        ({**LOCAL, "MEDICI_MODEL": ""}, "MEDICI_MODEL"),
        (
            {**LOCAL, "MEDICI_LOCAL_MODEL_API_KEY": "", "ANTHROPIC_API_KEY": "a-key"},
            "MEDICI_LOCAL_MODEL_API_KEY",
        ),
    ],
)
def test_missing_setting_is_refused_by_name(sent, env, names):
    with pytest.raises(ModelError, match=names):
        client_from_env(env)
    assert sent == []
