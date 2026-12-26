"""Google's Interactions API: JSON-schema answers, plain text and tool calls.

https://aistudio.google.com/api-reference/interactions-api/create-interaction
https://aistudio.google.com/docs/function-calling#stateless-function-calling

No request is stored, uses Google Search or reads a page: see ``providers.py`` for why.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from typing import Any

from medici.model.client import (
    SYSTEM_PROMPT,
    TEXT_SYSTEM_PROMPT,
    ModelError,
    checked_calls,
    count,
    request_json_with_retry,
)
from medici.model.http import default_post_json
from medici.model.turns import Entry, ToolCall, ToolSpec, Turn, UserText, grouped

logger = logging.getLogger(__name__)

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
_GENERATION = {
    "max_output_tokens": 16384,  # thinking counts towards it; the default model allows 65,536
    "thinking_level": "low",  # the lowest that every text model accepts
}
# Anything Google's filters block comes back as an HTTP 400, which http.py reports.
_UNUSABLE = {
    "incomplete": "gemini response truncated (status=incomplete)",
    "requires_continuation": "gemini response truncated (status=requires_continuation)",
    "failed": "gemini request failed",
    "cancelled": "gemini request was cancelled",
    "in_progress": "gemini response is not finished",
}

PostJson = Callable[[str, dict[str, str], dict[str, Any]], dict[str, Any]]


def _gemini_post_json(url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    return default_post_json(url, headers, body, provider="gemini")


def _content(text: str) -> list[dict[str, Any]]:
    return [{"type": "text", "text": text}]


def _user(text: str) -> dict[str, Any]:
    return {"type": "user_input", "content": _content(text)}


def _steps(conversation: Sequence[Entry]) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    for entry in grouped(conversation):
        if isinstance(entry, UserText):
            steps.append(_user(entry.text))
        elif isinstance(entry, Turn):
            steps += entry.raw  # with its thought steps and their signatures
        else:
            steps += [
                {
                    "type": "function_result",
                    "call_id": result.call_id,
                    "name": result.name,
                    "result": _content(result.content),
                    "is_error": result.is_error,
                }
                for result in entry
            ]
    return steps


class GeminiClient:
    def __init__(self, *, api_key: str, model: str, post_json: PostJson | None = None) -> None:
        if not api_key:
            raise ModelError("GEMINI_API_KEY is missing")
        if not model:
            raise ModelError("model name is missing")
        self._api_key = api_key
        self._model = model
        self._post_json = post_json or _gemini_post_json

    def _send(
        self, system: str, steps: list[dict[str, Any]], **more: Any
    ) -> tuple[str, list[dict[str, Any]]]:
        """The status of a usable answer, and its steps."""
        body = {
            **more,  # first, so it can never undo what follows
            "model": self._model,
            "store": False,  # Google keeps requests otherwise
            "system_instruction": system,
            "generation_config": _GENERATION,
            "input": steps,
        }
        # No Api-Revision header: Google's docs say it is not needed since June 2026.
        headers = {"content-type": "application/json", "x-goog-api-key": self._api_key}
        response = self._post_json(GEMINI_URL, headers, body)
        usage = response.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        logger.info(
            "gemini tokens input=%s output=%s thought=%s",
            count(usage.get("total_input_tokens")),
            count(usage.get("total_output_tokens")),
            count(usage.get("total_thought_tokens")),
        )
        status = response.get("status")
        if status not in ("completed", "requires_action"):
            known = _UNUSABLE.get(status) if isinstance(status, str) else None
            raise ModelError(known or "gemini response has an unknown status")
        found = response.get("steps")
        if not isinstance(found, list) or not found:
            raise ModelError("gemini response missing steps")
        if not all(isinstance(step, dict) for step in found):
            raise ModelError("gemini response has a step of an unknown shape")
        return status, found

    def _text(self, system: str, prompt: str, **more: Any) -> str:
        status, steps = self._send(system, [_user(prompt)], **more)
        if status != "completed":
            raise ModelError("gemini asked for a tool where none was offered")
        text = _words(steps)
        if not text.strip():
            raise ModelError("gemini response missing text")
        return text

    def complete_json(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        # Of the keywords Medici's schemas may use (KNOWN_SCHEMA_KEYS), Gemini ignores one: anyOf
        # when it stands beside a type. The answer is always validated here.
        # https://aistudio.google.com/docs/structured-output#json-schema-support
        response_format = {"type": "text", "mime_type": "application/json", "schema": schema}
        return request_json_with_retry(
            lambda: self._text(SYSTEM_PROMPT, prompt, response_format=response_format), schema
        )

    def complete_text(self, prompt: str) -> str:
        return self._text(TEXT_SYSTEM_PROMPT, prompt)

    def next_turn(self, conversation: Sequence[Entry], tools: Sequence[ToolSpec]) -> Turn:
        status, steps = self._send(
            TEXT_SYSTEM_PROMPT,
            _steps(conversation),
            tools=[
                {
                    "type": "function",
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.input_schema,
                }
                for tool in tools
            ],
        )
        calls = [
            ToolCall(str(s.get("id") or ""), str(s.get("name")), s.get("arguments"))  # type: ignore[arg-type]
            for s in steps
            if s.get("type") == "function_call"
        ]
        text = _words(steps)
        if status == "requires_action" and not calls:
            raise ModelError("gemini waits for an action but has no tool call")
        if not calls and not text.strip():
            raise ModelError("gemini response has neither text nor tool calls")
        return Turn(text, checked_calls(calls, tools), steps)


def _words(steps: list[dict[str, Any]]) -> str:
    """What the model wrote as its answer: never a thought, a call or a result."""
    return "".join(
        part["text"]
        for step in steps
        if step.get("type") == "model_output" and isinstance(step.get("content"), list)
        for part in step["content"]
        if isinstance(part, dict)
        and part.get("type") == "text"
        and isinstance(part.get("text"), str)
    )
