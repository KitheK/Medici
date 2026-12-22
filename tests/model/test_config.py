"""Choosing a model client from settings (no real network)."""

from __future__ import annotations

import traceback
from unittest import mock

import pytest

from medici.model.anthropic_client import ANTHROPIC_URL, AnthropicModelClient
from medici.model.client import ModelError, TransportError
from medici.model.config import APPROVED_PROVIDERS, client_from_env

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


def test_only_two_providers_are_approved():
    assert set(APPROVED_PROVIDERS) == {"anthropic", "local"}
    assert ANTHROPIC_URL.startswith(APPROVED_PROVIDERS["anthropic"].base_url + "/")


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
    assert url == APPROVED_PROVIDERS["local"].base_url + "/chat/completions"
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
