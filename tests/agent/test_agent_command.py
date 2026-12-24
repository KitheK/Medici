"""E14-4: ``python -m medici.agent`` asks before every save, and no answer means no."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from contextlib import closing
from datetime import UTC, datetime

import pytest

from medici.agent import __main__ as command
from medici.batch.runner import FetcherPool
from medici.listings.store import add_listings, init_listings, list_live, list_people
from medici.model.client import ModelError
from medici.store.db import connect, init_schema
from tests.batch.batch_fixture import PEOPLE, Rig, postings

MODEL_KEY = "invented-model-key-for-tests"
OPT_OUT_KEY = "invented-opt-out-key-for-tests-0123456789"
GOAL = "Research the newest listing"


class Screen:
    """The captured stdout, saying whether it is a terminal."""

    def __init__(self, stream, interactive: bool) -> None:
        self._stream, self._interactive = stream, interactive

    def isatty(self) -> bool:
        return self._interactive

    def __getattr__(self, name):
        return getattr(self._stream, name)


class Keyboard(io.StringIO):
    """A stdin that ``input`` reads these lines from. Counts how often it was read."""

    def __init__(self, answers, interactive: bool) -> None:
        super().__init__("".join(f"{answer}\n" for answer in answers))
        self._interactive, self.reads = interactive, 0

    def isatty(self) -> bool:
        return self._interactive

    def readline(self, *args) -> str:
        self.reads += 1
        return super().readline(*args)


class Planner:
    """A planning model that gives these replies in turn. Records the prompts."""

    def __init__(self, *replies) -> None:
        self.replies, self.prompts = list(replies), []

    def complete_json(self, prompt, schema):  # noqa: ARG002
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply


def call(tool, **arguments):
    return {"tool": tool, "arguments_json": json.dumps(arguments), "summary": ""}


def finish(summary="Done."):
    return {"tool": "finish", "arguments_json": "{}", "summary": summary}


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    for name in ("MEDICI_MODEL_PROVIDER", "MEDICI_MODEL", "MEDICI_DB"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", MODEL_KEY)
    monkeypatch.setenv("MEDICI_SUPPRESSION_KEY", OPT_OUT_KEY)


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "medici.db"
    with closing(connect(path)) as conn:
        init_schema(conn)
        init_listings(conn)
        add_listings(conn, postings(3), now=datetime.now(UTC))
    return path


@pytest.fixture
def terminal(monkeypatch):
    """Sit someone at the terminal who types these lines, or close one end of it."""

    def sit(*answers, stdin=True, stdout=True):
        keyboard = Keyboard(answers, stdin)
        monkeypatch.setattr(sys, "stdin", keyboard)
        monkeypatch.setattr(sys, "stdout", Screen(sys.stdout, stdout))
        return keyboard

    return sit


def ids(path) -> list[int]:
    with closing(connect(path)) as conn:
        return [row.id for row in list_live(conn, now=datetime.now(UTC))]


def saved(path) -> list[bool]:
    now = datetime.now(UTC)
    with closing(connect(path)) as conn:
        return [bool(list_people(conn, n, now=now)) for n in ids(path)]


def run(path, planner, *argv, rig=None, goal=GOAL):
    rig = rig or Rig()
    return command.main(
        [goal, "--db", str(path), "--budget", "5", *argv],
        make_client=lambda: planner,
        make_tools=rig.make_tools,
        pool=FetcherPool(rig.make_fetcher),
    )


def test_a_yes_saves_and_the_person_was_told_what(path, terminal, capsys):
    keyboard = terminal("yes")
    first = ids(path)[0]
    assert run(path, Planner(call("research_listing", listing_id=first), finish())) == 0
    out = capsys.readouterr().out
    assert keyboard.reads == 1 and saved(path) == [True, False, False]
    assert f"Medici wants to: Research listing {first}" in out
    assert "research_listing: done" in out


def test_every_save_is_asked_about_again(path, terminal):
    keyboard = terminal("yes", "no", "yes")
    calls = [call("research_listing", listing_id=n) for n in ids(path)]
    run(path, Planner(*calls, finish()))
    assert keyboard.reads == 3 and saved(path) == [True, False, True]


@pytest.mark.parametrize("answer", ["", " ", "no", "n", "yes please", "ok", "sure", "1", "true"])
def test_anything_but_a_clear_yes_saves_nothing(path, terminal, answer, capsys):
    terminal(answer)
    rig = Rig()
    run(path, Planner(call("research_listing", listing_id=ids(path)[0]), finish()), rig=rig)
    assert not any(saved(path)) and rig.transport.requests == []
    assert "research_listing: declined" in capsys.readouterr().out


def test_end_of_input_is_a_no(path, terminal):
    keyboard = terminal()
    run(path, Planner(call("research_listing", listing_id=ids(path)[0]), finish()))
    assert keyboard.reads == 1 and not any(saved(path))


@pytest.mark.parametrize("closed", ["stdin", "stdout"])
def test_a_yes_from_a_pipe_or_a_question_nobody_sees_is_a_no(path, terminal, closed, capsys):
    keyboard = terminal("yes", **{closed: False})
    run(path, Planner(call("research_listing", listing_id=ids(path)[0]), finish()))
    assert keyboard.reads == 0 and not any(saved(path))
    assert "nothing will be saved" in capsys.readouterr().out


def test_no_stdin_at_all_is_a_no(path, terminal, monkeypatch):
    terminal("yes")
    monkeypatch.setattr(sys, "stdin", None)
    run(path, Planner(call("research_listing", listing_id=ids(path)[0]), finish()))
    assert not any(saved(path))


def test_the_agent_can_find_the_listings_itself(path, terminal):
    terminal()
    planner = Planner(call("list_listings"), finish())
    run(path, planner)
    assert GOAL in planner.prompts[0]
    assert "Software Engineering Intern 0" in planner.prompts[1]


def test_the_output_gives_the_summary_as_the_models_and_the_cost_as_an_estimate(
    path, terminal, capsys
):
    terminal()
    assert run(path, Planner(finish("All \x1b[2Jgood."))) == 0
    out = capsys.readouterr().out
    assert "good." in out and "\x1b" not in out
    assert "The model's own summary" in out
    assert "Medici's own estimate" in out and "not the real bill" in out
    assert "of the $5 cap" in out


def test_a_tool_the_model_made_up_is_not_echoed(path, terminal, capsys):
    terminal()
    run(path, Planner(call("send_email\x1b[2J"), finish()))
    out = capsys.readouterr().out
    assert "unknown tool" in out and "send_email" not in out


def test_the_budget_and_a_goal_are_required(path):
    for argv in ([GOAL, "--db", str(path)], ["--budget", "5"], ["  ", "--budget", "5"]):
        with pytest.raises(SystemExit) as stop:
            command.main(argv)
        assert stop.value.code == 2


def test_the_cap_covers_planning(path, terminal, capsys):
    terminal()
    planner = Planner(finish())
    assert run(path, planner, "--budget", "0.000001") == 1
    assert planner.prompts == [] and "budget cap" in capsys.readouterr().out


def test_a_failed_planning_call_is_reported_without_its_message(path, terminal, capsys):
    terminal()
    assert run(path, Planner(ModelError("private detail"))) == 1
    out, err = capsys.readouterr()
    assert "model call failed" in out and "private detail" not in out + err


@pytest.mark.parametrize("error", [RuntimeError("private detail"), KeyboardInterrupt()])
def test_a_run_cut_short_still_shows_the_cost(path, terminal, capsys, error):
    terminal()
    assert run(path, Planner(call("list_listings"), error)) == 1
    out, err = capsys.readouterr()
    assert "Estimated cost" in out and "list_listings: ok" in out
    assert "private detail" not in out + err and "medici:" in err


@pytest.mark.parametrize("missing", ["ANTHROPIC_API_KEY", "MEDICI_SUPPRESSION_KEY"])
def test_a_missing_key_is_named_before_anything_is_fetched(
    path, terminal, capsys, monkeypatch, missing
):
    terminal("yes")
    monkeypatch.delenv(missing)
    planner = Planner(finish())
    assert run(path, planner) == 1
    out, err = capsys.readouterr()
    assert missing in err and "Nothing was fetched" in err
    assert MODEL_KEY not in out + err and OPT_OUT_KEY not in out + err
    assert planner.prompts == []


def test_a_database_that_does_not_exist_is_refused_and_not_made(tmp_path, capsys):
    missing = tmp_path / "medici.db"
    assert run(missing, Planner(finish())) == 1
    assert "No Medici database" in capsys.readouterr().err
    assert not missing.exists()


@pytest.mark.privacy
def test_a_run_prints_nobodys_name(path, terminal, capsys):
    terminal("yes")
    listing = ids(path)[0]
    steps = ("fetch_site", "extract_contacts", "score_contacts", "research_listing")
    run(path, Planner(*[call(tool, listing_id=listing) for tool in steps], finish()))
    out, err = capsys.readouterr()
    assert any(saved(path))
    for name in PEOPLE:
        assert name not in out + err


@pytest.mark.privacy
def test_the_models_summary_shows_no_one_without_their_source(path, terminal, capsys):
    terminal()
    listing = ids(path)[0]
    steps = ("fetch_site", "extract_contacts", "score_contacts")

    class Naming(Planner):
        """Puts everyone it was shown, and an address, in the summary."""

        def complete_json(self, prompt, schema):
            if self.replies:
                return super().complete_json(prompt, schema)
            self.known = [name for name in PEOPLE if name in prompt]
            return finish(f"Suspected: {', '.join(self.known)}, guess a.b@mail.example.test")

    planner = Naming(*[call(tool, listing_id=listing) for tool in steps])
    assert run(path, planner) == 0
    out = capsys.readouterr().out
    assert planner.known and "Suspected: " in out and "@" not in out
    for name in planner.known:
        assert not any(word in out for word in name.split())


@pytest.mark.integration
def test_the_module_runs_as_a_command_and_names_the_missing_keys(path):
    drop = {"ANTHROPIC_API_KEY", "MEDICI_SUPPRESSION_KEY", "MEDICI_MODEL_PROVIDER"}
    env = {name: value for name, value in os.environ.items() if name not in drop}
    done = subprocess.run(
        [sys.executable, "-m", "medici.agent", GOAL, "--budget", "1", "--db", str(path)],
        capture_output=True,
        text=True,
        input="yes\n",
        env=env | {"PYTHONPATH": "src"},
        timeout=60,
    )
    assert done.returncode == 1
    assert "ANTHROPIC_API_KEY" in done.stderr and "MEDICI_SUPPRESSION_KEY" in done.stderr
    assert "Traceback" not in done.stderr
