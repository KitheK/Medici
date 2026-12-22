"""OpenAI-compatible client (no real network). Shared behaviour: test_client_contract.py."""

from __future__ import annotations

import logging

import pytest

from medici.model.client import SYSTEM_PROMPT, ModelError
from medici.model.openai_compatible_client import OpenAICompatibleClient

SCHEMA = {
    "type": "object",
    "properties": {"title": {"type": "string"}},
    "required": ["title"],
}


def _reply(**choice) -> dict:
    return {"choices": [{"message": {"content": '{"title": "x"}'}, **choice}]}


def _client(reply: dict, sent: list | None = None, **overrides) -> OpenAICompatibleClient:
    def post_json(url: str, headers: dict, body: dict) -> dict:
        if sent is not None:
            sent.append((url, headers, body))
        return reply

    settings = {"base_url": "http://127.0.0.1:9999/v1/", "model": "test-model", "api_key": "k"}
    return OpenAICompatibleClient(**{**settings, **overrides}, post_json=post_json)


def test_sends_a_chat_completion_request():
    sent: list = []
    _client(_reply(), sent).complete_json("parse this", SCHEMA)
    url, headers, body = sent[0]
    assert url == "http://127.0.0.1:9999/v1/chat/completions"
    assert headers["authorization"] == "Bearer k"
    assert body["model"] == "test-model"
    assert body["messages"] == [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "parse this"},
    ]
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["schema"] == SCHEMA


@pytest.mark.parametrize("missing", ["base_url", "model", "api_key"])
def test_missing_setting_is_refused(missing):
    with pytest.raises(ModelError):
        _client(_reply(), **{missing: ""})


def test_plain_http_to_another_machine_is_refused():
    with pytest.raises(ModelError, match="https"):
        _client(_reply(), base_url="http://models.example.test/v1")


@pytest.mark.parametrize("reason", ["length", "content_filter"])
def test_incomplete_answer_is_refused(reason):
    with pytest.raises(ModelError):
        _client(_reply(finish_reason=reason)).complete_json("x", SCHEMA)


@pytest.mark.parametrize(
    "reply",
    [
        {"choices": []},
        {"choices": "text"},
        {"choices": ["text"]},
        {"choices": [{"message": None}]},
        {"choices": [{"message": {"content": None, "refusal": "no"}}]},
    ],
)
def test_malformed_response_is_a_model_error(reply):
    with pytest.raises(ModelError):
        _client(reply).complete_json("x", SCHEMA)


@pytest.mark.privacy
def test_only_numeric_token_counts_are_logged(caplog):
    caplog.set_level(logging.DEBUG)
    reply = {**_reply(), "usage": {"prompt_tokens": 11, "completion_tokens": "echoed prompt"}}
    _client(reply).complete_json("x", SCHEMA)
    assert "11" in caplog.text
    assert "echoed prompt" not in caplog.text
