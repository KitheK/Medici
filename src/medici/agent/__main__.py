"""``python -m medici.agent "Research listing 12" --budget 0.50``: let the model pick the steps.

The agent reads listings and company sites by itself, and asks here before every save. Only "yes"
or "y" typed at a terminal is a yes. No answer, the end of the input, or a run with no terminal
(a pipe or a scheduled task) is a no. Nothing is ever sent.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime

from medici.agent.loop import AgentRun, ModelPlanner, Step, run_agent
from medici.agent.pause import Approver, ask_on_terminal, deny_all, printable
from medici.agent.tools import Tool, build_tools
from medici.batch.budget import Budget
from medici.batch.command import (
    ESTIMATE_NOTE,
    Refused,
    add_common_arguments,
    allow_any_text,
    check_keys,
    open_database,
)
from medici.batch.runner import FetcherPool, MakeTools
from medici.logging.names import saved_names
from medici.logging.safe import RedactingFilter, install, redact
from medici.model import ModelClient
from medici.model.config import client_from_env
from medici.research.run import tools_from_env

_ENDINGS = {
    "budget": "Stopped at the budget cap.",
    "max_steps": "Stopped: the agent used all the steps one run allows.",
    "planner_failed": "Stopped: a model call failed.",
}


def _goal(text: str) -> str:
    if not text.strip():
        raise argparse.ArgumentTypeError("say what the agent should do")
    return text.strip()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m medici.agent", description=__doc__)
    parser.add_argument("goal", type=_goal, help='what to do, such as "Research listing 12"')
    add_common_arguments(parser)
    return parser


def _interactive() -> bool:
    """A person can both see the question and type the answer."""
    return all(stream is not None and stream.isatty() for stream in (sys.stdin, sys.stdout))


def _approver() -> Approver:
    if _interactive():
        print("You will be asked before every save. Anything but yes means no.")
        return ask_on_terminal
    print("No one is at a terminal to say yes, so nothing will be saved.")
    return deny_all


def _describe(step: Step, tools: Mapping[str, Tool]) -> str:
    """One line on a step: tool, outcome and counts. Never a name or a page's words."""
    result = step.result
    # The model can write anything as a tool's name.
    name = step.call.tool if step.call.tool in tools else "unknown tool"
    if result.get("error"):
        return f"{name}: {printable(str(result['error']))}"
    line = f"{name}: {result.get('status', 'ok')}"
    people = result.get("people")
    return f"{line}, people saved: {people}" if isinstance(people, int) else line


def _without_people(run: AgentRun) -> str:
    """The model's summary with names and addresses masked. A person is shown only with their
    source and excerpt, and the app does that for everyone saved."""
    shown = [
        person["name"]
        for step in run.steps
        if step.call.tool == "score_contacts"
        for person in step.result.get("people", ())
    ]
    return redact(printable(run.summary or ""), shown)


def main(
    argv: Sequence[str] | None = None,
    *,
    make_client: Callable[[], ModelClient] = client_from_env,
    make_tools: MakeTools = tools_from_env,
    pool: FetcherPool | None = None,
    mask: RedactingFilter | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    if mask:
        mask.names_from(lambda: saved_names(args.db))
    allow_any_text()
    budget = Budget(args.budget)
    try:
        check_keys()
        with open_database(args.db) as conn:
            print(f"Stopping at ${args.budget}. {ESTIMATE_NOTE}")
            client = make_client()
            tools = build_tools(
                conn,
                now=datetime.now(UTC),
                budget=budget,
                approve=_approver(),
                make_tools=make_tools,
                pool=pool,
                client=client,
            )
            print(flush=True)
            return _work(args.goal, ModelPlanner(client, tools, budget=budget), tools, budget)
    except Refused as error:
        print(f"medici: {error}", file=sys.stderr)
        return 1


def _work(goal: str, planner: ModelPlanner, tools: Mapping[str, Tool], budget: Budget) -> int:
    """Run the agent, showing each step, and what it cost however it ends."""
    run: AgentRun | None = None
    problem = ""
    try:
        run = run_agent(
            goal, planner, tools, on_step=lambda step: print(_describe(step, tools), flush=True)
        )
    except KeyboardInterrupt:
        problem = "Stopped."
    except Exception as error:  # noqa: BLE001 - a trace could print names from a page
        problem = f"Unexpected error ({type(error).__name__}), so the run was stopped."
    print()
    if run is not None and run.stopped == "finished":
        print(f"The model's own summary, not checked: {_without_people(run)}")
    elif run is not None:
        print(_ENDINGS[run.stopped])
    spent = format(budget.spent.cost, "f")
    print(f"Estimated cost: ${spent} of the ${budget.limit} cap.", flush=True)
    if problem:
        print(f"medici: {problem} Saves you already approved are kept.", file=sys.stderr)
    return 0 if run is not None and run.stopped == "finished" else 1


if __name__ == "__main__":
    # Installed here, before anything else runs, and not in main(): it changes the whole process,
    # which a test that calls main() must not do to the tests after it.
    raise SystemExit(main(mask=install()))
