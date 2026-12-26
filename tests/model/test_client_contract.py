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
from medici.model.gemini_client import GeminiClient
from medici.model.openai_client import OpenAIClient
from medici.model.openai_compatible_client import OpenAICompatibleClient
from medici.model.turns import ToolCall, ToolResult, ToolSpec, UserText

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
    """How one service shapes its answers. Add a case for every new client."""

    build: Callable[[Any], ModelClient]
    wrap: Callable[[str], dict]  # an answer that is only text
    ask: Callable[[str, list[tuple[str, str, dict]]], dict]  # text, then (id, tool, arguments)
    cut: Callable[[str], dict]  # an answer stopped by the length limit


def _said(text: str) -> dict:
    """An OpenAI ``message`` item."""
    part = {"type": "output_text", "text": text, "annotations": []}
    return {"type": "message", "role": "assistant", "status": "completed", "content": [part]}


CASES = {
    "anthropic": Case(
        build=lambda post: AnthropicModelClient(api_key=KEY, post_json=post),
        wrap=lambda text: {
            "content": [{"type": "text", "text": text}],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 1, "output_tokens": 2},
        },
        ask=lambda text, calls: {
            "content": [
                {"type": "text", "text": text},
                *(
                    {"type": "tool_use", "id": i, "name": name, "input": given}
                    for i, name, given in calls
                ),
            ],
            "stop_reason": "tool_use",
        },
        cut=lambda text: {
            "content": [{"type": "text", "text": text}],
            "stop_reason": "max_tokens",
        },
    ),
    "openai": Case(
        build=lambda post: OpenAIClient(api_key=KEY, post_json=post),
        wrap=lambda text: {
            "status": "completed",
            "error": None,
            "incomplete_details": None,
            "output": [{"type": "reasoning", "id": "rs_1", "summary": []}, _said(text)],
            "usage": {"input_tokens": 1, "output_tokens": 2},
        },
        ask=lambda text, calls: {
            "status": "completed",
            "output": [
                _said(text),
                *(
                    {
                        "type": "function_call",
                        "id": f"fc_{n}",
                        "call_id": i,
                        "name": name,
                        "arguments": json.dumps(given),
                    }
                    for n, (i, name, given) in enumerate(calls)
                ),
            ],
        },
        cut=lambda text: {
            "status": "incomplete",
            "incomplete_details": {"reason": "max_output_tokens"},
            "output": [_said(text)],
        },
    ),
    "openai-compatible": Case(
        build=lambda post: OpenAICompatibleClient(
            base_url="http://127.0.0.1:9999/v1", model="test-model", api_key=KEY, post_json=post
        ),
        wrap=lambda text: {
            "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 2},
        },
        ask=lambda text, calls: {
            "choices": [
                {
                    "message": {
                        "content": text,
                        "tool_calls": [
                            {
                                "id": i,
                                "type": "function",
                                "function": {"name": name, "arguments": json.dumps(given)},
                            }
                            for i, name, given in calls
                        ],
                    },
                    "finish_reason": "tool_calls",
                }
            ],
        },
        cut=lambda text: {
            "choices": [{"message": {"content": text}, "finish_reason": "length"}],
        },
    ),
    "gemini": Case(
        build=lambda post: GeminiClient(api_key=KEY, model="test-model", post_json=post),
        wrap=lambda text: {
            "status": "completed",
            "steps": [
                {"type": "thought", "signature": "sig-0"},
                {"type": "model_output", "content": [{"type": "text", "text": text}]},
            ],
            "usage": {"total_input_tokens": 1, "total_output_tokens": 2},
        },
        ask=lambda text, calls: {
            "status": "requires_action",
            "steps": [
                {"type": "model_output", "content": [{"type": "text", "text": text}]},
                *(
                    {"type": "function_call", "id": i, "name": name, "arguments": given}
                    for i, name, given in calls
                ),
            ],
        },
        cut=lambda text: {
            "status": "incomplete",
            "steps": [{"type": "model_output", "content": [{"type": "text", "text": text}]}],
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
        self.bodies: list[dict] = []

    def __call__(self, url: str, headers: dict, body: dict) -> dict:
        self.calls += 1
        self.bodies.append(json.loads(json.dumps(body)))  # as sent: later changes do not count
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


# --- text and tools -----------------------------------------------------------------------------

LOOK = ToolSpec(
    "open_role",
    "Open one role.",
    {
        "type": "object",
        "properties": {"id": {"type": "integer"}},
        "required": ["id"],
        "additionalProperties": False,
    },
)


def test_text_comes_back_as_written(case):
    assert case.build(Replies(case.wrap("Two words."))).complete_text(PROMPT) == "Two words."


def test_a_cut_answer_is_never_passed_on(case):
    for call in (
        lambda client: client.complete_text(PROMPT),
        lambda client: client.next_turn([UserText(PROMPT)], [LOOK]),
    ):
        with pytest.raises(ModelError, match="truncated"):
            call(case.build(Replies(case.cut("Half a sen"))))


def test_a_tool_is_asked_for_answered_and_the_model_goes_on(case):
    post = Replies(
        case.ask(
            "Let me look.", [("call-1", "open_role", {"id": 4}), ("c-2", "open_role", {"id": 5})]
        ),
        case.wrap("Both are open."),
    )
    client = case.build(post)
    talk = [UserText(PROMPT)]
    first = client.next_turn(talk, [LOOK])
    assert first.text == "Let me look."
    assert first.calls == (
        ToolCall("call-1", "open_role", {"id": 4}),
        ToolCall("c-2", "open_role", {"id": 5}),
    )
    talk += [
        first,
        ToolResult("call-1", "open_role", "role four"),
        ToolResult("c-2", "open_role", "role five", is_error=True),
    ]
    last = client.next_turn(talk, [LOOK])
    assert (last.text, last.calls) == ("Both are open.", ())
    sent = json.dumps(post.bodies[1])
    for part in (PROMPT, "Let me look.", "call-1", "role four", "c-2", "role five", "open_role"):
        assert part in sent


@pytest.mark.parametrize(
    "calls",
    [
        [("c", "send_email", {"id": 1})],  # not offered
        [("c", "open_role", {"id": "four"})],
        [("c", "open_role", {})],
        [("c", "open_role", {"id": 1, "also": 2})],
        [("c", "open_role", {"id": 1}), ("c", "open_role", {"id": 2})],  # one id for two
        [("", "open_role", {"id": 1})],
    ],
)
def test_a_wrong_tool_call_is_refused(case, calls):
    with pytest.raises(ModelError):
        case.build(Replies(case.ask("", calls))).next_turn([UserText(PROMPT)], [LOOK])


@pytest.mark.privacy
def test_a_failed_text_answer_shows_nothing(case, caplog):
    caplog.set_level(logging.DEBUG)
    with pytest.raises(ModelError) as caught:
        case.build(Replies(case.cut(RESPONSE))).complete_text(PROMPT)
    shown = "".join(traceback.format_exception(caught.value)) + caplog.text
    for secret in (KEY, PROMPT, RESPONSE):
        assert secret not in shown


@pytest.mark.privacy
def test_turns_show_none_of_what_was_said(case, caplog):
    caplog.set_level(logging.DEBUG)
    post = Replies(case.ask(RESPONSE, [("c", "open_role", {"id": 4})]))
    turn = case.build(post).next_turn([UserText(PROMPT)], [LOOK])
    shown = f"{turn!r}{UserText(PROMPT)!r}{ToolResult('c', 'open_role', RESPONSE)!r}{caplog.text}"
    for secret in (KEY, PROMPT, RESPONSE):
        assert secret not in shown
