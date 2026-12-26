"""The shared tools. Whoever calls them, the rules are applied here.

Assume the caller is a model that may be careless, or steered by text in a posting. So a tool that
replaces or deletes only asks, until the caller comes back with the user's yes to that very
question, and no tool sends, applies, connects, or reads or changes a key, a preference or a file.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import threading
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from medici.batch.budget import Budget, BudgetExhausted, MeteredClient
from medici.batch.runner import SHARED_POOL, FetcherPool, MakeTools
from medici.logging.safe import get_logger
from medici.model.client import (
    ModelClient,
    ModelError,
    SchemaValidationError,
    validate_against_schema,
)
from medici.research.run import tools_from_env
from medici.store.suppression import suppression_key_from_env
from medici.tools.base import Call, Effect, NeedsConfirmation, Result, Tool, ToolProblem
from medici.tools.database import OpenDatabase
from medici.tools.view import View

log = get_logger(__name__)

SPENT = (
    "The spending limit for this run is used up, so this was not done. The user can set a higher "
    "one when they start Medici's tools."
)
NOT_SET_UP = "No AI provider is ready. The user can add a key under Keys in their Medici profile."
NO_ANSWER = "The AI provider did not give a usable answer, so nothing was saved. Try again."
_BUSY = "Medici's database is in use by another part of Medici. Try again in a moment."
_DATABASE = "Medici's database could not be used."
_FAILED = "Medici could not finish this."


@dataclass
class Session:
    """What the tools of one registry share."""

    open_database: OpenDatabase
    now: Callable[[], datetime]
    budget: Budget
    make_tools: MakeTools
    client: ModelClient | None
    pool: FetcherPool
    opt_out_key: Callable[[], bytes]
    # The budget and the fetchers' rate limits are not safe to use from two calls at once.
    one_at_a_time: threading.Lock = field(default_factory=threading.Lock)
    # So that only this registry's own questions can be answered with a yes.
    secret: bytes = field(default_factory=lambda: secrets.token_bytes(32), repr=False)

    @contextmanager
    def view(self) -> Iterator[View]:
        with self.open_database() as conn:
            yield self.view_of(conn)

    def view_of(self, conn: sqlite3.Connection) -> View:
        return View(conn, now=self.now(), opt_out_key=self.opt_out_key)

    def require_budget(self) -> None:
        """Before the user is asked anything, so that they are not asked in vain."""
        if self.budget.remaining <= 0:
            raise ToolProblem(SPENT)

    def model(self) -> ModelClient:
        """The chosen provider, within the budget. Made each time: the user may choose another."""
        if self.client is not None:
            return MeteredClient(self.client, self.budget)
        from medici.model.config import client_from_env

        try:
            return MeteredClient(client_from_env(), self.budget)
        except ModelError:
            raise ToolProblem(NOT_SET_UP) from None

    def spending(self) -> dict[str, str]:
        """By Medici's own estimate: the real bill can be higher."""
        return {"estimated_usd_left": format(self.budget.remaining.quantize(_CENT), "f")}


_CENT = Decimal("0.01")


def build(
    open_database: OpenDatabase,
    *,
    now: Callable[[], datetime],
    budget: Budget,
    make_tools: MakeTools = tools_from_env,
    client: ModelClient | None = None,
    pool: FetcherPool | None = None,
    opt_out_key: Callable[[], bytes] = suppression_key_from_env,
) -> dict[str, Tool]:
    """The tools, by name.

    ``open_database`` gives a new connection for each use (``medici.tools.database_at``). ``now``
    is asked at each call. ``client`` writes and reads (by default the provider the user chose);
    ``make_tools`` gives research its tools, as in the batch. All but the first three are for tests.
    """
    from medici.tools import drafts, people, roles

    session = Session(
        open_database, now, budget, make_tools, client, pool or SHARED_POOL, opt_out_key
    )
    tools = [*roles.tools(session), *people.tools(session), *drafts.tools(session)]
    return {tool.name: tool for tool in tools}


Act = Callable[[Session, Call], Mapping[str, Any] | NeedsConfirmation]


def tool(
    session: Session,
    act: Act,
    *,
    name: str,
    title: str,
    description: str,
    input_schema: dict[str, Any],
    effects: tuple[Effect, ...],
    alone: bool = True,
) -> Tool:
    """``act`` as a tool: arguments checked, results cleaned, every error made safe to show.

    ``alone``: it may use the budget or read a site, so it waits for any other that does.
    """

    def answer(arguments: dict[str, Any], digest: str | None) -> Result:
        try:
            validate_against_schema(arguments, input_schema, path="input")
        except SchemaValidationError as error:  # names a field, never a value
            raise ToolProblem(f"This does not fit what {name} takes. {error}.") from None

        def ask(question: str, where: str, state: Any) -> NeedsConfirmation | None:
            seen = json.dumps([name, arguments, state], sort_keys=True, default=str)
            made = hmac.new(session.secret, seen.encode("utf-8", "replace"), hashlib.sha256)
            if digest is not None and hmac.compare_digest(
                digest.encode("utf-8", "replace"), made.hexdigest().encode()
            ):
                return None
            return NeedsConfirmation(question, where, made.hexdigest())

        found = act(session, Call(arguments, ask))
        with session.view() as view:
            if isinstance(found, NeedsConfirmation):
                return NeedsConfirmation(view.own.sweep(found.question), found.where, found.digest)
            return view.own.sweep(dict(found))

    def run(
        arguments: dict[str, Any], confirmed: bool = False, *, digest: str | None = None
    ) -> Result:
        problem, outcome = _FAILED, "failed"
        try:
            agreed = digest if confirmed is True else None
            with session.one_at_a_time if alone else nullcontext():
                result = answer(arguments, agreed)
            outcome = "asked" if isinstance(result, NeedsConfirmation) else "done"
            log.info("tool=%s outcome=%s", name, outcome)
            return result
        except ToolProblem as error:
            problem, outcome = str(error), "refused"
        except BudgetExhausted:
            problem, outcome = SPENT, "budget"
        except ModelError:
            problem = NO_ANSWER
        except sqlite3.OperationalError as error:
            busy = "locked" in str(error) or "busy" in str(error)
            problem, outcome = (_BUSY, "busy") if busy else (_DATABASE, "failed")
        except sqlite3.Error:
            problem = _DATABASE
        except Exception as error:  # its message could hold anything, so only its kind is kept
            outcome = type(error).__name__
        log.info("tool=%s outcome=%s", name, outcome)
        # Raised here, not above, so that the first error and its message are not attached.
        raise ToolProblem(problem)

    return Tool(name, title, description, input_schema, effects, run)
