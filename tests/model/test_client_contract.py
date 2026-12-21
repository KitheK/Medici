"""One set of tests that every HTTP model client must pass (no real network)."""

from __future__ import annotations

import json
import logging
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest

from medici.model.anthropic_client import AnthropicModelClient
from medici.model.client import ModelClient, ModelError, TransportError
from medici.model.local_client import LocalModelClient
from medici.model.openai_compatible_client import OpenAICompatibleClient

SCHEMA = {
    "type": "object",
    "properties": {"title": {"type": "string"}},
    "required": ["title"],
    "additionalProperties": False,
}
KEY = "key-must-stay-private"
PROMPT = "prompt-must-stay-private"
RESPONSE = "response-must-stay-private"


@dataclass(frozen=True)
class Case:
    build: Callable[[Any], ModelClient]
    wrap: Callable[[str], dict]


CASES = {
    "anthropic": Case(
        build=lambda post: AnthropicModelClient(api_key=KEY, post_json=post),
        wrap=lambda text: {
            "content": [{"type": "text", "text": text}],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 1, "output_tokens": 2},
        },
    ),
    "local": Case(
        build=lambda post: LocalModelClient(post_json=post),
        wrap=lambda text: {"message": {"content": text}},
    ),
    "openai-compatible": Case(
        build=lambda post: OpenAICompatibleClient(
            base_url="http://127.0.0.1:9999/v1", model="test-model", api_key=KEY, post_json=post
        ),
        wrap=lambda text: {
            "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 2},
        },
    ),
}


@pytest.fixture(params=CASES.values(), ids=CASES.keys())
def case(request) -> Case:
    return request.param


class Replies:
    """Stands in for the HTTP POST: returns or raises each queued reply in turn."""

    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.calls = 0

    def __call__(self, url: str, headers: dict, body: dict) -> dict:
        self.calls += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def test_returns_valid_json(case):
    post = Replies(case.wrap(json.dumps({"title": "Engineer"})))
    assert case.build(post).complete_json(PROMPT, SCHEMA) == {"title": "Engineer"}
    assert post.calls == 1


@pytest.mark.parametrize("bad", ["not json", '{"title": 3}', "[]"])
def test_retries_once_on_bad_output(case, bad):
    post = Replies(case.wrap(bad), case.wrap('{"title": "Engineer"}'))
    assert case.build(post).complete_json(PROMPT, SCHEMA) == {"title": "Engineer"}
    assert post.calls == 2


def test_raises_after_second_bad_output(case):
    post = Replies(case.wrap("bad"), case.wrap("bad"), case.wrap('{"title": "late"}'))
    with pytest.raises(ModelError):
        case.build(post).complete_json(PROMPT, SCHEMA)
    assert post.calls == 2


def test_transport_failure_is_raised_without_a_second_call(case):
    post = Replies(TransportError("HTTP 500"), case.wrap('{"title": "late"}'))
    with pytest.raises(ModelError):
        case.build(post).complete_json(PROMPT, SCHEMA)
    assert post.calls == 1


def test_empty_response_is_a_model_error(case):
    with pytest.raises(ModelError):
        case.build(Replies({})).complete_json(PROMPT, SCHEMA)


@pytest.mark.privacy
@pytest.mark.parametrize("bad", [RESPONSE, json.dumps({"title": "x", RESPONSE: 1})])
def test_errors_and_logs_hold_no_key_prompt_or_response(case, bad, caplog):
    caplog.set_level(logging.DEBUG)
    post = Replies(case.wrap(bad), case.wrap(bad))
    with pytest.raises(ModelError) as exc_info:
        case.build(post).complete_json(PROMPT, SCHEMA)
    shown = "".join(traceback.format_exception(exc_info.value)) + caplog.text
    for secret in (KEY, PROMPT, RESPONSE):
        # Source lines in the traceback name the constants, never their values.
        assert secret not in shown
