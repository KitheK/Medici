"""Client for any service that accepts OpenAI-style chat completion requests.

Build it through ``medici.model.config``, which holds the approved providers.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from medici.model.client import SYSTEM_PROMPT, ModelError, request_json_with_retry
from medici.model.http import default_post_json, is_loopback_url

logger = logging.getLogger(__name__)

PostJson = Callable[[str, dict[str, str], dict[str, Any]], dict[str, Any]]


def _post_json(url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    return default_post_json(url, headers, body, provider="openai-compatible")


def _count(usage: Any, key: str) -> int | None:
    """A token count, or None: anything else a provider puts there must not reach a log."""
    value = usage.get(key) if isinstance(usage, dict) else None
    return value if isinstance(value, int) else None


def _answer_text(response: dict[str, Any]) -> str:
    choices = response.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise ModelError("openai-compatible response missing choices")
    choice = choices[0]
    if choice.get("finish_reason") == "length":
        raise ModelError("openai-compatible response truncated (finish_reason=length)")
    if choice.get("finish_reason") == "content_filter":
        raise ModelError("openai-compatible response blocked (finish_reason=content_filter)")
    message = choice.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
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

    def complete_json(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        def fetch_text() -> str:
            body = {
                "model": self._model,
                "max_tokens": 4096,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                # A hint only: providers differ, so the answer is always validated here.
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "medici_response", "schema": schema},
                },
            }
            headers = {
                "content-type": "application/json",
                "authorization": f"Bearer {self._api_key}",
            }
            response = self._post_json(self._url, headers, body)
            usage = response.get("usage")
            logger.info(
                "openai-compatible tokens input=%s output=%s",
                _count(usage, "prompt_tokens"),
                _count(usage, "completion_tokens"),
            )
            return _answer_text(response)

        return request_json_with_retry(fetch_text, schema)
