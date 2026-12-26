"""E14-4: ``python -m medici.batch`` needs a cap and both keys, and prints the run report."""

from __future__ import annotations

import os
import subprocess
import sys
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from medici.batch import __main__ as command
from medici.batch.runner import FetcherPool
from medici.listings.store import add_listings, init_listings, list_live, list_people
from medici.store.db import connect, init_schema
from tests.batch.batch_fixture import PEOPLE, Rig, postings

MODEL_KEY = "invented-model-key-for-tests"
OPT_OUT_KEY = "invented-opt-out-key-for-tests-0123456789"


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    for name in (
        "MEDICI_MODEL_PROVIDER",
        "MEDICI_SEARCH_PROVIDER",
        "MEDICI_MODEL",
        "MEDICI_DB",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", MODEL_KEY)
    monkeypatch.setenv("MEDICI_SUPPRESSION_KEY", OPT_OUT_KEY)


@pytest.fixture
def path(tmp_path):
    """A database file holding four live listings."""
    path = tmp_path / "medici.db"
    with closing(connect(path)) as conn:
        init_schema(conn)
        init_listings(conn)
        add_listings(conn, postings(4), now=datetime.now(UTC))
    return path


def people(path) -> list[int]:
    """How many people each live listing has, newest posting first."""
    now = datetime.now(UTC)
    with closing(connect(path)) as conn:
        return [len(list_people(conn, row.id, now=now)) for row in list_live(conn, now=now)]


def run(path, *argv, rig=None, make_tools=None):
    rig = rig or Rig()
    return command.main(
        ["--db", str(path), *argv],
        make_tools=make_tools or rig.make_tools,
        pool=FetcherPool(rig.make_fetcher),
    )


def test_the_budget_cap_is_required(path, capsys):
    with pytest.raises(SystemExit) as stop:
        run(path)
    assert stop.value.code == 2
    assert "--budget" in capsys.readouterr().err


@pytest.mark.parametrize("amount", ["0", "-1", "nan", "inf", "1e9", "two", "$2", "", "."])
def test_a_cap_that_is_not_a_plain_amount_is_refused(path, amount):
    with pytest.raises(SystemExit) as stop:
        run(path, f"--budget={amount}")
    assert stop.value.code == 2


@pytest.mark.parametrize("limit", ["0", "-3", "some"])
def test_a_limit_below_one_is_refused(path, limit):
    with pytest.raises(SystemExit) as stop:
        run(path, "--budget", "5", f"--limit={limit}")
    assert stop.value.code == 2


def test_every_live_listing_is_researched_and_the_report_printed(path, capsys):
    assert run(path, "--budget", "5") == 0
    out = capsys.readouterr().out
    assert all(people(path))
    assert "Listings 4: 4 done, 0 failed, 0 stopped, 0 skipped" in out
    assert "of a $5 cap" in out


def test_the_output_says_the_cap_is_an_estimate_and_not_the_bill(path, capsys):
    run(path, "--budget", "5")
    out = capsys.readouterr().out
    assert "Medici's own estimate" in out and "not the real bill" in out


def test_the_limit_takes_the_newest_postings(path, capsys):
    assert run(path, "--budget", "5", "--limit", "1") == 0
    assert [count > 0 for count in people(path)] == [True, False, False, False]
    assert "Listings 1: 1 done" in capsys.readouterr().out


def test_a_second_run_goes_on_to_listings_with_nobody_yet(path, capsys):
    run(path, "--budget", "5", "--limit", "1")
    run(path, "--budget", "5", "--limit", "1")
    assert [count > 0 for count in people(path)] == [True, True, False, False]
    assert "1 already with people" in capsys.readouterr().out


def test_again_researches_listings_that_have_people(path, capsys):
    run(path, "--budget", "5")
    capsys.readouterr()
    assert run(path, "--budget", "5") == 0
    assert "Nothing to research" in capsys.readouterr().out
    assert run(path, "--budget", "5", "--again") == 0
    assert "Listings 4: 4 done" in capsys.readouterr().out


def test_a_cap_too_small_for_one_listing_saves_nobody_and_says_so(path, capsys):
    rig = Rig()
    assert run(path, "--budget", "0.000001", rig=rig) == 1
    out = capsys.readouterr().out
    assert "(stopped: budget)" in out and "0 done" in out
    assert not any(people(path))
    assert rig.model.calls == 0


@pytest.mark.parametrize("missing", ["ANTHROPIC_API_KEY", "MEDICI_SUPPRESSION_KEY"])
def test_a_missing_key_is_named_before_anything_is_fetched(path, capsys, monkeypatch, missing):
    monkeypatch.delenv(missing)
    rig = Rig()
    assert run(path, "--budget", "5", rig=rig) == 1
    out, err = capsys.readouterr()
    assert missing in err and "Nothing was fetched" in err
    assert MODEL_KEY not in out + err and OPT_OUT_KEY not in out + err
    assert rig.transport.requests == [] and rig.model.calls == 0


def test_both_missing_keys_are_named_at_once(path, capsys, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    monkeypatch.delenv("MEDICI_SUPPRESSION_KEY")
    assert run(path, "--budget", "5") == 1
    err = capsys.readouterr().err
    assert "ANTHROPIC_API_KEY" in err and "MEDICI_SUPPRESSION_KEY" in err


def test_only_the_chosen_providers_keys_are_asked_for(path, capsys, monkeypatch):
    monkeypatch.setenv("MEDICI_MODEL_PROVIDER", "openai")
    monkeypatch.setenv("MEDICI_SEARCH_PROVIDER", "anthropic")
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert run(path, "--budget", "5") == 1
    err = capsys.readouterr().err
    assert "OPENAI_API_KEY is missing; ANTHROPIC_API_KEY is missing" in err
    monkeypatch.setenv("MEDICI_SEARCH_PROVIDER", "none")
    assert run(path, "--budget", "5") == 1
    assert "ANTHROPIC" not in capsys.readouterr().err


def test_without_web_search_it_says_that_only_company_sites_are_read(path, capsys, monkeypatch):
    monkeypatch.setenv("MEDICI_SEARCH_PROVIDER", "none")
    assert run(path, "--budget", "5") == 0
    out = capsys.readouterr().out
    assert "No web search is chosen, so only the companies' own sites are read." in out


def test_an_opt_out_key_that_is_too_short_is_refused_without_showing_it(path, capsys, monkeypatch):
    monkeypatch.setenv("MEDICI_SUPPRESSION_KEY", "short-secret")
    assert run(path, "--budget", "5") == 1
    out, err = capsys.readouterr()
    assert "MEDICI_SUPPRESSION_KEY" in err and "short-secret" not in out + err


def test_a_database_that_does_not_exist_is_refused_and_not_made(tmp_path, capsys):
    missing = tmp_path / "none" / "medici.db"
    assert run(missing, "--budget", "5") == 1
    assert "No Medici database" in capsys.readouterr().err
    assert not missing.exists() and not missing.parent.exists()


def test_a_file_that_is_not_a_database_is_refused(tmp_path, capsys):
    path = tmp_path / "medici.db"
    path.write_text("notes " * 500, encoding="utf-8")
    assert run(path, "--budget", "5") == 1
    assert "not a Medici database" in capsys.readouterr().err


def test_the_database_comes_from_medici_db(path, capsys, monkeypatch):
    monkeypatch.setenv("MEDICI_DB", str(path))
    rig = Rig()
    argv = ["--budget", "5", "--limit", "1"]
    pool = FetcherPool(rig.make_fetcher)
    assert command.main(argv, make_tools=rig.make_tools, pool=pool) == 0
    assert "Listings 1: 1 done" in capsys.readouterr().out


@pytest.mark.privacy
def test_the_output_names_nobody(path, capsys):
    run(path, "--budget", "5")
    out, err = capsys.readouterr()
    assert any(people(path))
    for name in PEOPLE:
        assert name not in out + err


def _failing_on_second(rig, error):
    made = []

    def make_tools(conn, posting):
        made.append(posting)
        tools = rig.make_tools(conn, posting)
        if len(made) < 2:
            return tools

        def check(_person):
            raise error

        return replace(tools, is_suppressed=check)

    return make_tools


def test_a_failed_opt_out_check_stops_the_run_and_still_reports_the_money(path, capsys):
    rig = Rig()
    make_tools = _failing_on_second(rig, RuntimeError("private detail"))
    assert run(path, "--budget", "5", rig=rig, make_tools=make_tools) == 1
    out, err = capsys.readouterr()
    assert "opt-out" in err and "private detail" not in out + err
    assert "Listings 1: 1 done" in out
    # The report's cost covers the listing that was cut off, not only the one that finished.
    calls = int(out.split("Model calls: ")[1].split(",")[0])
    assert calls == rig.model.calls


def test_ctrl_c_stops_the_run_and_still_prints_the_report(path, capsys):
    rig = Rig()
    make_tools = _failing_on_second(rig, KeyboardInterrupt())
    assert run(path, "--budget", "5", rig=rig, make_tools=make_tools) == 1
    out, err = capsys.readouterr()
    assert "Stopped" in err and "Listings 1: 1 done" in out
    assert [count > 0 for count in people(path)] == [True, False, False, False]


@pytest.mark.integration
def test_the_module_runs_as_a_command_and_names_the_missing_keys(path):
    drop = {"ANTHROPIC_API_KEY", "MEDICI_SUPPRESSION_KEY", "MEDICI_MODEL_PROVIDER"}
    env = {name: value for name, value in os.environ.items() if name not in drop}
    done = subprocess.run(
        [sys.executable, "-m", "medici.batch", "--budget", "1", "--db", str(path)],
        capture_output=True,
        text=True,
        env=env | {"PYTHONPATH": "src"},
        timeout=60,
    )
    assert done.returncode == 1
    assert "ANTHROPIC_API_KEY" in done.stderr and "MEDICI_SUPPRESSION_KEY" in done.stderr
    assert "Traceback" not in done.stderr
