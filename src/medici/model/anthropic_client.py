"""Anthropic's Messages API: JSON-schema answers, plain text and tool calls.

https://platform.claude.com/docs/en/build-with-claude/structured-outputs
https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview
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
from medici.settings import keys

logger = logging.getLogger(__name__)

HAIKU_MODEL = "claude-haiku-5-5"
ANTHROPIC_BASE_URL = "https://api.anthropic.com"
ANTHROPIC_URL = f"{ANTHROPIC_BASE_URL}/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
_MAX_TOKENS = 4096

PostJson = Callable[[str, dict[str, str], dict[str, Any]], dict[str, Any]]


def _anthropic_post_json(url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    return default_post_json(url, headers, body, provider="anthropic")


def _message(entry: Any) -> dict[str, Any]:
    if isinstance(entry, UserText):
        return {"role": "user", "content": entry.text}
    if isinstance(entry, Turn):
        return {"role": "assistant", "content": entry.raw}
    return {
        "role": "user",
        "content": [
            {
                "type": "tool_result",
                "tool_use_id": result.call_id,
                "content": result.content,
                "is_error": result.is_error,
            }
            for result in entry
        ],
    }


class AnthropicModelClient:
    """Production model client targeting Claude Haiku 5.5."""

    def __init__(
        self,
        *,
        api_key: str,
        post_json: PostJson | None = None,
        model: str = HAIKU_MODEL,
    ) -> None:
        if not api_key:
            raise ModelError("ANTHROPIC_API_KEY is missing")
        self._api_key = api_key
        self._post_json = post_json or _anthropic_post_json
        self._model = model

    @classmethod
    def from_env(cls) -> AnthropicModelClient:
        return cls(api_key=keys.current(keys.ANTHROPIC))

    def _send(self, system: str, messages: list[dict[str, Any]], **more: Any) -> list[Any]:
        """The blocks of a whole answer."""
        body = {
            "model": self._model,
            "max_tokens": _MAX_TOKENS,
            "system": system,
            "messages": messages,
            **more,
        }
        headers = {
            "content-type": "application/json",
            "x-api-key": self._api_key,
            "anthropic-version": ANTHROPIC_VERSION,
        }
        response = self._post_json(ANTHROPIC_URL, headers, body)
        usage = response.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        logger.info(
            "anthropic tokens input=%s output=%s",
            count(usage.get("input_tokens")),
            count(usage.get("output_tokens")),
        )
        if response.get("stop_reason") == "max_tokens":
            raise ModelError("anthropic response truncated (stop_reason=max_tokens)")
        if response.get("stop_reason") == "refusal":
            raise ModelError("anthropic refused the request")
        blocks = response.get("content")
        if not isinstance(blocks, list) or not blocks:
            raise ModelError("anthropic response missing content")
        return blocks

    def complete_json(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        def fetch_text() -> str:
            blocks = self._send(
                SYSTEM_PROMPT,
                [{"role": "user", "content": prompt}],
                output_config={"format": {"type": "json_schema", "schema": schema}},
            )
            return _text(blocks)

        return request_json_with_retry(fetch_text, schema)

    def complete_text(self, prompt: str) -> str:
        return _text(self._send(TEXT_SYSTEM_PROMPT, [{"role": "user", "content": prompt}]))

    def next_turn(self, conversation: Sequence[Entry], tools: Sequence[ToolSpec]) -> Turn:
        blocks = self._send(
            TEXT_SYSTEM_PROMPT,
            [_message(entry) for entry in grouped(conversation)],
            tools=[
                {
                    "name": tool.name,
                    "description": tool.description,
                    "input_schema": tool.input_schema,
                }
                for tool in tools
            ],
        )
        calls = [
            ToolCall(str(b.get("id") or ""), str(b.get("name")), b.get("input"))  # type: ignore[arg-type]
            for b in blocks
            if isinstance(b, dict) and b.get("type") == "tool_use"
        ]
        return Turn(_words(blocks), checked_calls(calls, tools), blocks)


def _words(blocks: list[Any]) -> str:
    return "".join(
        block["text"]
        for block in blocks
        if isinstance(block, dict)
        and block.get("type") == "text"
        and isinstance(block.get("text"), str)
    )


def _text(blocks: list[Any]) -> str:
    text = _words(blocks)
    if not text.strip():
        raise ModelError("anthropic response missing text block")
    return text
