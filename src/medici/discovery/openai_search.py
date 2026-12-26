"""Web search through the OpenAI Responses API.

OpenAI runs the searches. This client never opens a result page itself.
https://developers.openai.com/api/docs/guides/tools-web-search

A quote comes only from ``web_search_call.results[].snippet``. A ``url_citation`` marks a place in
the model's own words, so it is never evidence.
"""

from __future__ import annotations

import re
from typing import Any

from medici.discovery.search import SYSTEM_PROMPT, Citation, LimitedSearch, SearchAnswer
from medici.model.client import ModelError
from medici.model.openai_client import LUNA_MODEL, PostJson, respond, words

# What the model may do with a page it found. Only what a search itself returned is a result.
_PAGE_ACTIONS = ("open_page", "find_in_page")
# "([site](https://...))" after a statement. It would spoil a PERSON line.
_LINK = re.compile(r"[ \t]*\(\[[^\]\n]{0,300}\]\([^)\n]{0,2000}\)\)")


def _action(call: dict[str, Any]) -> Any:
    action = call.get("action")
    return action.get("type") if isinstance(action, dict) else None


def _citations(call: dict[str, Any]) -> list[Citation]:
    results = call.get("results")
    if _action(call) in _PAGE_ACTIONS or not isinstance(results, list):
        return []
    found = []
    for result in results:
        if not isinstance(result, dict) or result.get("type") != "text_result":
            continue
        url, title, snippet = result.get("url"), result.get("title"), result.get("snippet")
        if isinstance(url, str) and isinstance(snippet, str) and snippet.strip():
            found.append(Citation(url, title if isinstance(title, str) else "", snippet))
    return found


class _Ran:
    def __init__(self, items: list[dict[str, Any]]) -> None:
        self._items = items
        self._calls = [item for item in items if item.get("type") == "web_search_call"]

    @property
    def searches(self) -> int:
        # A page the model opened is not billed as a search, but max_tool_calls counts it too. So
        # it counts here: the client then never allows more than the request itself does.
        return len(self._calls)

    def answer(self) -> SearchAnswer:
        if not self._calls:
            raise ModelError("OpenAI answered without searching the web")
        citations = tuple(one for call in self._calls for one in _citations(call))
        if not citations:
            raise ModelError(
                "OpenAI returned no text from the pages it found, so no quote can be checked"
            )
        return SearchAnswer(_LINK.sub("", words(self._items)), citations, self.searches)


class OpenAISearchClient(LimitedSearch):
    """Make a new client for each listing: one client runs at most five searches in its life."""

    def __init__(
        self, *, api_key: str, post_json: PostJson | None = None, model: str = LUNA_MODEL
    ) -> None:
        super().__init__()
        if not api_key:
            raise ModelError("OPENAI_API_KEY is missing")
        self._api_key = api_key
        self._post_json = post_json
        self._model = model

    def _run(self, prompt: str, allowed: int) -> _Ran:
        items = respond(
            self._post_json,
            self._api_key,
            self._model,
            SYSTEM_PROMPT,
            input=[{"role": "user", "content": prompt}],
            tools=[
                {
                    "type": "web_search",
                    "search_context_size": "low",
                    "external_web_access": True,
                }
            ],
            tool_choice="required",  # an answer without a search proves nothing
            max_tool_calls=allowed,
            include=["web_search_call.results"],
        )
        return _Ran(items)
