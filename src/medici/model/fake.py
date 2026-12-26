"""Deterministic fake model client for tests."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from medici.model.client import SchemaValidationError, checked_calls, validate_against_schema
from medici.model.turns import Entry, ToolSpec, Turn, grouped


class FakeModelClient:
    """Returns queued answers and records what was asked (no network).

    A dict answers ``complete_json``, a string ``complete_text`` and a ``Turn`` ``next_turn``.
    """

    def __init__(self, responses: Iterable[Any] | None = None) -> None:
        self._responses = list(responses or [])
        self.prompts: list[str] = []
        self.conversations: list[tuple[Entry, ...]] = []

    def _next(self) -> Any:
        if not self._responses:
            raise SchemaValidationError("fake model has no queued responses")
        return self._responses.pop(0)

    def complete_text(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return str(self._next())

    def next_turn(self, conversation: Sequence[Entry], tools: Sequence[ToolSpec]) -> Turn:
        grouped(conversation)  # refuses what a real service would
        self.conversations.append(tuple(conversation))
        turn: Turn = self._next()
        checked_calls(turn.calls, tools)
        return turn

    def complete_json(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.prompts.append(prompt)
        data = self._next()
        validate_against_schema(data, schema)
        return data
