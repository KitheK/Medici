"""The shapes the tools share: a tool, its result, a question for the user, and a problem."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

# read: changes nothing. spend: uses the AI provider or web search. save: adds something.
# replace and delete: take away something the user has, so they ask first.
Effect = Literal["read", "spend", "save", "replace", "delete"]


class ToolProblem(Exception):  # noqa: N818 - the name says what happened
    """The call could not be done as asked. The message is Medici's own and safe to show."""


@dataclass(frozen=True, slots=True)
class NeedsConfirmation:
    """Nothing was changed. Put ``question`` to the user, never to a model.

    After their yes, call ``run`` again with the same arguments, ``confirmed=True`` and this
    ``digest``. The digest stands for exactly what the question described: if that has changed, or
    there is no digest, the question is asked again. It holds nothing readable, and only the
    registry that made it accepts it.
    """

    question: str = field(repr=False)  # an opt-out names the person
    where: str  # the page of Medici where the user can do the same
    digest: str = field(repr=False)


# A plain JSON-ready dict when the work is done.
Result = dict[str, Any] | NeedsConfirmation


class Run(Protocol):
    def __call__(
        self, arguments: dict[str, Any], confirmed: bool = False, *, digest: str | None = None
    ) -> Result:
        """Raises ``ToolProblem``, and nothing else."""


@dataclass(frozen=True, slots=True)
class Tool:
    name: str
    title: str
    description: str
    input_schema: dict[str, Any]  # the JSON Schema subset ``medici.model.client`` checks
    effects: tuple[Effect, ...]
    run: Run = field(repr=False)


@dataclass(frozen=True, slots=True)
class Call:
    """One call, after its arguments were checked."""

    arguments: dict[str, Any] = field(repr=False)
    # question, where, and the state it describes -> the question, or None after a yes to it
    ask: Callable[[str, str, Any], NeedsConfirmation | None] = field(repr=False)


def schema(required: dict[str, Any], optional: dict[str, Any] | None = None) -> dict[str, Any]:
    """An object with these fields and no others."""
    return {
        "type": "object",
        "properties": {**required, **(optional or {})},
        "required": list(required),
        "additionalProperties": False,
    }


def text(description: str) -> dict[str, Any]:
    return {"type": "string", "description": description}


def number(description: str) -> dict[str, Any]:
    return {"type": "integer", "description": description}


ROLE_ID = number("The role's number, from list_roles.")
