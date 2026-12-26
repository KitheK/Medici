"""What a conversation with tools is made of, the same for every provider.

A client turns these into its service's own request, and the service's answer into a ``Turn``.
Nothing here shows its text in a repr: it can hold a posting, a page or a name.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """A tool the model may ask for. ``input_schema`` uses the subset ``model.client`` checks."""

    name: str
    description: str = field(repr=False)
    input_schema: dict[str, Any] = field(repr=False)


@dataclass(frozen=True, slots=True)
class UserText:
    text: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class ToolCall:
    """The model asks for a tool. The arguments are its words: check them before use."""

    id: str
    name: str
    arguments: dict[str, Any] = field(repr=False)


@dataclass(frozen=True, slots=True)
class ToolResult:
    call_id: str
    name: str
    content: str = field(repr=False)
    is_error: bool = False


@dataclass(frozen=True, slots=True)
class Turn:
    """One answer: some text, the tools asked for, or both. No calls means the model is done.

    ``raw`` is what the service sent, which must go back to it unchanged in the next request. Only
    the client that made the turn reads it.
    """

    text: str = field(repr=False)
    calls: tuple[ToolCall, ...] = ()
    raw: Any = field(default=None, repr=False)


Entry = UserText | Turn | ToolResult


def grouped(conversation: Sequence[Entry]) -> list[UserText | Turn | list[ToolResult]]:
    """The conversation with the results of one turn together, as services want them.

    Raises ``ValueError`` when a tool that was asked for has no result, or the other way round: a
    service would refuse it with a message that is harder to read.
    """
    found: list[UserText | Turn | list[ToolResult]] = []
    waiting: set[str] = set()
    for entry in conversation:
        if isinstance(entry, ToolResult):
            if entry.call_id not in waiting:
                raise ValueError("a tool result answers no call")
            waiting.discard(entry.call_id)
            if found and isinstance(found[-1], list):
                found[-1].append(entry)
            else:
                found.append([entry])
            continue
        if waiting:
            raise ValueError("a tool call has no result")
        if isinstance(entry, Turn):
            waiting = {call.id for call in entry.calls}
        found.append(entry)
    if waiting:
        raise ValueError("a tool call has no result")
    if not found or isinstance(found[-1], Turn):
        raise ValueError("a conversation ends with the user or with tool results")
    return found
