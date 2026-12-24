"""The human pause: a tool that saves runs only after a person says yes.

The pause comes before the tool runs, so nothing is fetched, searched or saved for it until then.
The person is shown what the tool will save, in words. Only ``True`` is a yes: any other answer,
an approver that raises, or a closed terminal is a no, and the tool reports that it was declined.
With no approver given, nobody is there to say yes, so nothing is saved (``deny_all``). A request
that was declined is declined again without asking.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from medici.logging.safe import get_logger

if TYPE_CHECKING:
    from medici.agent.tools import Tool

log = get_logger(__name__)

DECLINED: dict[str, Any] = {"status": "declined", "saved": False}
_YES = frozenset({"y", "yes"})


@dataclass(frozen=True, slots=True)
class SaveRequest:
    """What a saving tool asks to do. ``what`` is written for the person deciding."""

    tool: str
    arguments: dict[str, Any]
    what: str


Approver = Callable[[SaveRequest], object]


def deny_all(_request: SaveRequest) -> bool:
    """The approver when nobody is there to ask."""
    return False


def printable(text: str) -> str:
    """``text`` with no control characters, so it cannot move the cursor or redraw a line."""
    return "".join(ch if ch.isprintable() else " " for ch in text)


def ask_on_terminal(
    request: SaveRequest,
    *,
    ask: Callable[[str], str] = input,
    show: Callable[[str], None] = print,
) -> bool:
    """Show what will be saved and wait for the person to type yes."""
    # A title or company comes from a listing anyone could write: no control characters, so it
    # cannot redraw the prompt.
    show(f"Medici wants to: {printable(request.what)}")
    try:
        answer = ask("Save? Type yes to go ahead: ")
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in _YES


def _approved(approve: Approver, request: SaveRequest) -> bool:
    try:
        return approve(request) is True
    except Exception:
        log.warning("agent approval failed tool=%s", request.tool)
        return False


def guarded(tool: Tool, approve: Approver) -> Tool:
    """``tool`` behind the pause if it saves; ``tool`` itself if it does not."""
    if not tool.saves:
        return tool
    describe = tool.describe or (lambda _arguments: f"run {tool.name} and save what it finds")
    inner = tool.run
    # Asked once: a request the person declined is declined again without asking, so a planner
    # (or a page steering it) cannot wear them down.
    declined: set[str] = set()

    def run(arguments: dict[str, Any]) -> dict[str, Any]:
        key = json.dumps(arguments, sort_keys=True, default=str)
        if key in declined:
            log.info("agent tool=%s approved=no (asked before)", tool.name)
            return dict(DECLINED)
        request = SaveRequest(tool=tool.name, arguments=dict(arguments), what=describe(arguments))
        if not _approved(approve, request):
            declined.add(key)
            log.info("agent tool=%s approved=no", tool.name)
            return dict(DECLINED)
        log.info("agent tool=%s approved=yes", tool.name)
        return inner(arguments)

    return replace(tool, run=run)


__all__ = [
    "DECLINED",
    "Approver",
    "SaveRequest",
    "ask_on_terminal",
    "deny_all",
    "guarded",
    "printable",
]
