"""OpenAI's Responses API: JSON-schema answers, plain text and tool calls.

https://developers.openai.com/api/docs/guides/structured-outputs
https://developers.openai.com/api/docs/guides/function-calling
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Sequence
from typing import Any

from medici.model.client import (
    SYSTEM_PROMPT,
    TEXT_SYSTEM_PROMPT,
    InvalidModelOutputError,
    ModelError,
    TransportError,
    checked_calls,
    count,
    request_json_with_retry,
)
from medici.model.http import default_post_json
from medici.model.turns import Entry, ToolCall, ToolSpec, Turn, UserText, grouped

logger = logging.getLogger(__name__)

LUNA_MODEL = "gpt-6-luna"
OPENAI_URL = "https://api.openai.com/v1/responses"
# Reasoning counts towards this, so it is higher than an answer needs.
_MAX_OUTPUT_TOKENS = 16_000

PostJson = Callable[[str, dict[str, str], dict[str, Any]], dict[str, Any]]


def _post(url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    return default_post_json(url, headers, body, provider="openai")


def respond(
    post_json: PostJson | None, api_key: str, model: str, system: str, **more: Any
) -> list[dict[str, Any]]:
    """The items of one whole answer. Errors never quote the request or the response."""
    body = {
        "model": model,
        "instructions": system,
        "reasoning": {"effort": "low"},
        "max_output_tokens": _MAX_OUTPUT_TOKENS,
        **more,
        "store": False,  # without it OpenAI keeps the request and the answer; nobody can change it
    }
    headers = {"content-type": "application/json", "authorization": f"Bearer {api_key}"}
    try:
        response = (post_json or _post)(OPENAI_URL, headers, body)
    except (OSError, ValueError) as exc:
        # The message could quote the key or the response.
        raise TransportError(f"openai request failed: {type(exc).__name__}") from None
    if not isinstance(response, dict):
        raise ModelError("openai response was not a JSON object")
    usage = response.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    logger.info(
        "openai tokens input=%s output=%s",
        count(usage.get("input_tokens")),
        count(usage.get("output_tokens")),
    )
    _check_finished(response)
    items = response.get("output")
    if not isinstance(items, list) or not items or not all(isinstance(i, dict) for i in items):
        raise ModelError("openai response missing output")
    if any(part.get("type") == "refusal" for item in items for part in _parts(item)):
        raise ModelError("openai refused the request")
    return items


def _check_finished(response: dict[str, Any]) -> None:
    if response.get("error") or response.get("status") == "failed":
        raise ModelError("openai reported an error")
    if response.get("status") == "completed":
        return
    details = response.get("incomplete_details")
    reason = details.get("reason") if isinstance(details, dict) else None
    if reason == "max_output_tokens":
        raise ModelError("openai response truncated (max_output_tokens)")
    if reason == "content_filter":
        raise ModelError("openai response blocked (content_filter)")
    raise ModelError("openai response did not finish")


def _parts(item: dict[str, Any]) -> list[dict[str, Any]]:
    content = item.get("content") if item.get("type") == "message" else None
    return [p for p in content if isinstance(p, dict)] if isinstance(content, list) else []


def words(items: list[dict[str, Any]]) -> str:
    """What the model wrote. Its remarks on the way are left out once there is a final answer."""
    final = [item for item in items if item.get("phase") == "final_answer"]
    return "".join(
        part["text"]
        for item in final or items
        for part in _parts(item)
        if part.get("type") == "output_text" and isinstance(part.get("text"), str)
    )


def _text(items: list[dict[str, Any]]) -> str:
    text = words(items)
    if not text.strip():
        raise ModelError("openai response missing text")
    return text


def _is_strict(schema: Any, *, root: bool = True) -> bool:
    """True when OpenAI can enforce the schema as it is.

    It wants every property required and no others allowed. A schema that says otherwise is sent
    without strict mode: making a property required would change what the caller asked for.
    """
    if not isinstance(schema, dict):
        return False
    if "anyOf" in schema:
        return not root and all(_is_strict(one, root=False) for one in schema["anyOf"])
    kind = schema.get("type")
    if root and kind != "object":
        return False
    if kind == "object":
        properties = schema.get("properties")
        return (
            isinstance(properties, dict)
            and schema.get("additionalProperties") is False
            and "required" in schema
            and set(schema["required"]) == set(properties)
            and all(_is_strict(one, root=False) for one in properties.values())
        )
    if kind == "array":
        return _is_strict(schema.get("items"), root=False)
    return kind is not None or "enum" in schema


def _items(entry: Any) -> list[dict[str, Any]]:
    if isinstance(entry, UserText):
        return [{"role": "user", "content": entry.text}]
    if isinstance(entry, Turn):
        return entry.raw
    return [
        {
            "type": "function_call_output",
            "call_id": result.call_id,
            # The API has no field that says a tool failed.
            "output": f"Error: {result.content}" if result.is_error else result.content,
        }
        for result in entry
    ]


def _call(item: dict[str, Any]) -> ToolCall:
    try:
        arguments = json.loads(item.get("arguments"))  # type: ignore[arg-type]
    except (TypeError, ValueError, RecursionError):
        raise InvalidModelOutputError("the arguments of a tool call are not JSON") from None
    return ToolCall(str(item.get("call_id") or ""), str(item.get("name")), arguments)


class OpenAIClient:
    def __init__(
        self, *, api_key: str, post_json: PostJson | None = None, model: str = LUNA_MODEL
    ) -> None:
        if not api_key:
            raise ModelError("OPENAI_API_KEY is missing")
        self._api_key = api_key
        self._post_json = post_json
        self._model = model

    def _send(self, system: str, given: list[dict[str, Any]], **more: Any) -> list[dict[str, Any]]:
        return respond(self._post_json, self._api_key, self._model, system, input=given, **more)

    def complete_json(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        def fetch_text() -> str:
            wanted = {
                "type": "json_schema",
                "name": "medici_response",
                "schema": schema,
                "strict": _is_strict(schema),
            }
            given = [{"role": "user", "content": prompt}]
            return _text(self._send(SYSTEM_PROMPT, given, text={"format": wanted}))

        return request_json_with_retry(fetch_text, schema)

    def complete_text(self, prompt: str) -> str:
        return _text(self._send(TEXT_SYSTEM_PROMPT, [{"role": "user", "content": prompt}]))

    def next_turn(self, conversation: Sequence[Entry], tools: Sequence[ToolSpec]) -> Turn:
        items = self._send(
            TEXT_SYSTEM_PROMPT,
            [item for entry in grouped(conversation) for item in _items(entry)],
            tools=[
                {
                    "type": "function",
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.input_schema,
                    "strict": _is_strict(tool.input_schema),
                }
                for tool in tools
            ],
            # Nothing is stored, so the model's reasoning has to travel with the conversation.
            include=["reasoning.encrypted_content"],
        )
        calls = [_call(item) for item in items if item.get("type") == "function_call"]
        return Turn(words(items), checked_calls(calls, tools), items)
