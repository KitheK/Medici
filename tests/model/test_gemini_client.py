"""Gemini's Interactions API client (no real network)."""

from __future__ import annotations

import io
import json
import logging
import urllib.error
import urllib.request
from typing import Any

import pytest

from medici.model.client import InvalidModelOutputError, ModelError
from medici.model.gemini_client import GeminiClient
from medici.model.providers import PROVIDERS
from medici.model.turns import ToolCall, ToolResult, ToolSpec, UserText

KEY = "invented-gemini-key"
SECRET = "words-that-must-stay-private"
SCHEMA = {
    "type": "object",
    "properties": {"title": {"type": "string"}},
    "required": ["title"],
    "additionalProperties": False,
}
LOOK = ToolSpec(
    "open_role",
    "Open one role.",
    {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]},
)
CALL = {"type": "function_call", "id": "c-1", "name": "open_role", "arguments": {"id": 4}}


def _said(*texts: str) -> dict[str, Any]:
    return {"type": "model_output", "content": [{"type": "text", "text": t} for t in texts]}


class Service:
    """Stands in for the HTTP POST, and keeps what was sent."""

    def __init__(self, *answers: dict[str, Any]) -> None:
        self.answers = list(answers)
        self.sent: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    def __call__(self, url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
        self.sent.append((url, headers, json.loads(json.dumps(body))))
        return self.answers.pop(0)

    def client(self) -> GeminiClient:
        return GeminiClient(api_key=KEY, model="gemini-3.5-flash-lite", post_json=self)


def _answer(*steps: Any, status: str = "completed") -> dict[str, Any]:
    return {"status": status, "steps": list(steps)}


def test_the_list_of_providers_builds_this_client():
    assert isinstance(PROVIDERS["gemini"].build(KEY), GeminiClient)


@pytest.mark.parametrize("missing", [{"api_key": ""}, {"model": ""}])
def test_a_key_and_a_model_are_needed(missing):
    with pytest.raises(ModelError, match="missing"):
        GeminiClient(**{"api_key": KEY, "model": "some-model", **missing})


@pytest.mark.privacy
def test_requests_are_not_stored_and_hold_no_search_or_server_state():
    service = Service(
        _answer(_said('{"title": "Engineer"}')),
        _answer(_said("Hello.")),
        _answer(CALL, status="requires_action"),
        _answer(_said("Done.")),
    )
    client = service.client()
    client.complete_json("a posting", SCHEMA)
    client.complete_text("a posting")
    talk: list[Any] = [UserText("a posting")]
    talk.append(client.next_turn(talk, [LOOK]))
    talk.append(ToolResult("c-1", "open_role", "role four"))
    client.next_turn(talk, [LOOK])

    # The exact fields: anything new (search, a stored conversation, an agent) needs a decision.
    always = {"model", "input", "system_instruction", "generation_config", "store"}
    bodies = [body for _, _, body in service.sent]
    assert [set(body) for body in bodies] == [
        always | {"response_format"},
        always,
        always | {"tools"},
        always | {"tools"},
    ]
    for url, headers, body in service.sent:
        assert url == "https://generativelanguage.googleapis.com/v1beta/interactions"
        assert headers == {"content-type": "application/json", "x-goog-api-key": KEY}
        assert body["store"] is False
        assert KEY not in json.dumps(body)
        assert set(body["generation_config"]) == {"max_output_tokens", "thinking_level"}
        assert {tool["type"] for tool in body.get("tools", [])} <= {"function"}
        assert {step["type"] for step in body["input"]} <= {
            "user_input",
            "model_output",
            "function_call",
            "function_result",
        }


def test_the_schema_goes_as_a_json_response_format():
    service = Service(_answer(_said('{"title": "Engineer"}')))
    service.client().complete_json("a posting", SCHEMA)
    assert service.sent[0][2]["response_format"] == {
        "type": "text",
        "mime_type": "application/json",
        "schema": SCHEMA,
    }


def test_the_models_steps_go_back_unchanged_before_the_results():
    steps = [
        {"type": "thought", "signature": "sig-1", "summary": []},
        _said("Let me look."),
        {**CALL, "a_new_field": {"kept": True}},
        {"type": "thought", "signature": "sig-2"},
        {**CALL, "id": "c-2", "arguments": {"id": 5}},
    ]
    service = Service(_answer(*steps, status="requires_action"), _answer(_said("Both are open.")))
    client = service.client()
    question = UserText("Which are open?")
    turn = client.next_turn([question], [LOOK])
    assert turn.text == "Let me look."
    assert turn.calls == (
        ToolCall("c-1", "open_role", {"id": 4}),
        ToolCall("c-2", "open_role", {"id": 5}),
    )
    client.next_turn(
        [
            question,
            turn,
            ToolResult("c-1", "open_role", "role four"),
            ToolResult("c-2", "open_role", "not found", is_error=True),
        ],
        [LOOK],
    )
    assert service.sent[1][2]["input"] == [
        {"type": "user_input", "content": [{"type": "text", "text": "Which are open?"}]},
        *steps,
        {
            "type": "function_result",
            "call_id": "c-1",
            "name": "open_role",
            "result": [{"type": "text", "text": "role four"}],
            "is_error": False,
        },
        {
            "type": "function_result",
            "call_id": "c-2",
            "name": "open_role",
            "result": [{"type": "text", "text": "not found"}],
            "is_error": True,
        },
    ]


def test_only_text_the_model_wrote_as_its_answer_is_returned():
    service = Service(
        _answer(
            {"type": "thought", "summary": [{"type": "text", "text": "a thought"}]},
            {"type": "function_result", "result": [{"type": "text", "text": "a result"}]},
            {
                "type": "model_output",
                "content": [
                    {"type": "text", "text": "Two "},
                    {"type": "image", "text": "a picture"},
                    {"type": "text", "text": 5},
                    "loose",
                ],
            },
            _said("words."),
        )
    )
    assert service.client().complete_text("x") == "Two words."


@pytest.mark.privacy
@pytest.mark.parametrize(
    ("status", "says"),
    [
        ("incomplete", "truncated"),
        ("requires_continuation", "truncated"),
        ("failed", "request failed"),
        ("cancelled", "cancelled"),
        ("in_progress", "not finished"),
        (SECRET, "unknown status"),
        (None, "unknown status"),
        ([SECRET], "unknown status"),
    ],
)
def test_an_unusable_status_is_a_fixed_error_and_nothing_is_retried(status, says, caplog):
    caplog.set_level(logging.DEBUG)
    answer = _answer(_said('{"title": "' + SECRET + '"}'), CALL)
    answer |= {"status": status, "errors": [{"code": "safety", "message": SECRET}]}
    for ask in (
        lambda client: client.complete_json("x", SCHEMA),
        lambda client: client.complete_text("x"),
        lambda client: client.next_turn([UserText("x")], [LOOK]),
    ):
        service = Service(answer)
        with pytest.raises(ModelError, match=says) as caught:
            ask(service.client())
        assert SECRET not in str(caught.value) + caplog.text
        assert len(service.sent) == 1


@pytest.mark.privacy
def test_a_refusal_is_a_model_error_without_googles_words(monkeypatch):
    # What its filters block comes back as an HTTP 400 whose body says why.
    def refuse(self, request, **kwargs):
        body = io.BytesIO(json.dumps({"error": {"code": "safety", "message": SECRET}}).encode())
        raise urllib.error.HTTPError(request.full_url, 400, SECRET, {}, body)

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", refuse)
    with pytest.raises(ModelError) as caught:
        GeminiClient(api_key=KEY, model="some-model").complete_text("x")
    assert str(caught.value) == "gemini HTTP 400"


@pytest.mark.parametrize("steps", [None, [], "text", ["text"], [None]])
def test_steps_of_an_unknown_shape_are_refused(steps):
    for ask in (
        lambda client: client.complete_text("x"),
        lambda client: client.next_turn([UserText("x")], [LOOK]),
    ):
        with pytest.raises(ModelError):
            ask(Service({"status": "completed", "steps": steps}).client())


def test_a_turn_needs_words_or_calls():
    thought = {"type": "thought", "signature": "sig"}
    with pytest.raises(ModelError, match="neither text nor tool calls"):
        Service(_answer(thought)).client().next_turn([UserText("x")], [LOOK])
    with pytest.raises(ModelError, match="no tool call"):
        Service(_answer(_said("Hm."), status="requires_action")).client().next_turn(
            [UserText("x")], [LOOK]
        )


def test_text_never_passes_when_the_model_waits_for_a_tool():
    service = Service(_answer(_said("Let me look."), CALL, status="requires_action"))
    with pytest.raises(ModelError, match="tool"):
        service.client().complete_text("x")


@pytest.mark.parametrize("given", ['{"id": 4}', None, [4]])
def test_arguments_are_an_object(given):
    service = Service(_answer({**CALL, "arguments": given}, status="requires_action"))
    with pytest.raises(InvalidModelOutputError):
        service.client().next_turn([UserText("x")], [LOOK])


def test_only_token_counts_are_logged(caplog):
    caplog.set_level(logging.DEBUG)
    usage = {"total_input_tokens": 11, "total_output_tokens": 7, "total_thought_tokens": SECRET}
    Service({**_answer(_said("Hello.")), "usage": usage}).client().complete_text(SECRET)
    assert "gemini tokens input=11 output=7 thought=None" in caplog.text
    assert SECRET not in caplog.text
