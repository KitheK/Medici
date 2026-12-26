"""Client for any service that accepts OpenAI-style chat completion requests.

Build it through ``medici.model.config``, which holds the approved providers.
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
    checked_calls,
    count,
    request_json_with_retry,
)
from medici.model.http import default_post_json, is_loopback_url
from medici.model.turns import Entry, ToolCall, ToolSpec, Turn, UserText, grouped

logger = logging.getLogger(__name__)

PostJson = Callable[[str, dict[str, str], dict[str, Any]], dict[str, Any]]


def _post_json(url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    return default_post_json(url, headers, body, provider="openai-compatible")


def _message(response: dict[str, Any]) -> dict[str, Any]:
    choices = response.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise ModelError("openai-compatible response missing choices")
    choice = choices[0]
    if choice.get("finish_reason") == "length":
        raise ModelError("openai-compatible response truncated (finish_reason=length)")
    if choice.get("finish_reason") == "content_filter":
        raise ModelError("openai-compatible response blocked (finish_reason=content_filter)")
    message = choice.get("message")
    if not isinstance(message, dict):
        raise ModelError("openai-compatible response missing message.content")
    return message


def _text(message: dict[str, Any]) -> str:
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ModelError("openai-compatible response missing message.content")
    return content


class OpenAICompatibleClient:
    """Calls ``<base_url>/chat/completions`` and checks the answer against the schema."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str,
        post_json: PostJson | None = None,
    ) -> None:
        if not base_url:
            raise ModelError("model base URL is missing")
        if not model:
            raise ModelError("model name is missing")
        if not api_key:
            raise ModelError("model API key is missing")
        if not base_url.startswith("https://") and not is_loopback_url(base_url):
            raise ModelError("model base URL must use https unless it is a loopback address")
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._model = model
        self._api_key = api_key
        self._post_json = post_json or _post_json

    def _send(self, system: str, messages: list[dict[str, Any]], **more: Any) -> dict[str, Any]:
        """The message of a whole answer."""
        body = {
            "model": self._model,
            "max_tokens": 4096,
            "messages": [{"role": "system", "content": system}, *messages],
            **more,
        }
        headers = {
            "content-type": "application/json",
            "authorization": f"Bearer {self._api_key}",
        }
        response = self._post_json(self._url, headers, body)
        usage = response.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        logger.info(
            "openai-compatible tokens input=%s output=%s",
            count(usage.get("prompt_tokens")),
            count(usage.get("completion_tokens")),
        )
        return _message(response)

    def complete_json(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        def fetch_text() -> str:
            message = self._send(
                SYSTEM_PROMPT,
                [{"role": "user", "content": prompt}],
                # A hint only: servers differ, so the answer is always validated here.
                response_format={
                    "type": "json_schema",
                    "json_schema": {"name": "medici_response", "schema": schema},
                },
            )
            return _text(message)

        return request_json_with_retry(fetch_text, schema)

    def complete_text(self, prompt: str) -> str:
        return _text(self._send(TEXT_SYSTEM_PROMPT, [{"role": "user", "content": prompt}]))

    def next_turn(self, conversation: Sequence[Entry], tools: Sequence[ToolSpec]) -> Turn:
        messages: list[dict[str, Any]] = []
        for entry in grouped(conversation):
            if isinstance(entry, UserText):
                messages.append({"role": "user", "content": entry.text})
            elif isinstance(entry, Turn):
                messages.append(entry.raw)
            else:
                messages += [
                    {"role": "tool", "tool_call_id": one.call_id, "content": one.content}
                    for one in entry
                ]
        message = self._send(
            TEXT_SYSTEM_PROMPT,
            messages,
            tools=[
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.input_schema,
                    },
                }
                for tool in tools
            ],
        )
        calls = message.get("tool_calls") or []
        content = message.get("content")
        if not isinstance(calls, list) or not (calls or isinstance(content, str)):
            raise ModelError("openai-compatible response has neither text nor tool calls")
        return Turn(
            content if isinstance(content, str) else "",
            checked_calls(map(_call, calls), tools),
            {"role": "assistant", "content": content, "tool_calls": calls}
            if calls
            else {"role": "assistant", "content": content},
        )


def _call(item: Any) -> ToolCall:
    function = item.get("function") if isinstance(item, dict) else None
    if not isinstance(function, dict):
        raise InvalidModelOutputError("a tool call has an unknown shape")
    try:
        arguments = json.loads(function.get("arguments") or "{}")
    except (TypeError, ValueError):
        raise InvalidModelOutputError("the arguments of a tool call are not JSON") from None
    return ToolCall(str(item.get("id") or ""), str(function.get("name")), arguments)
