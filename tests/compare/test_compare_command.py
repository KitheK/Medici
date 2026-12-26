"""The whole command on made-up answers: what it shows, what it writes, and when it stops."""

from __future__ import annotations

import json
from collections.abc import Callable

import pytest

from medici.batch.budget import budget_for
from medici.compare import __main__ as command
from medici.compare import rehearsal
from medici.compare.run import measure
from medici.model import ModelError
from medici.model.providers import PROVIDERS
from medici.optout.service import opt_out_person
from medici.posting import Posting
from medici.settings import choice, keys
from medici.store.db import connect, init_schema
from medici.store.identity import PersonKey
from medici.store.suppression import suppression_key_from_env

NAME = "Tamsin Rook"
KEYS = {name: f"invented-{name}-key-0001" for name in ("anthropic", "openai", "gemini")}


@pytest.fixture
def setup(monkeypatch, tmp_path):
    monkeypatch.setenv("MEDICI_KEYS_DIR", str(tmp_path / "keys"))
    for provider in PROVIDERS.values():
        monkeypatch.delenv(provider.key_variable, raising=False)
    for name in ("MEDICI_SUPPRESSION_KEY", "MEDICI_SUPPRESSION_KEY_FILE"):
        monkeypatch.delenv(name, raising=False)
    postings = tmp_path / "postings.json"
    rows = [{"company": f"Oakmoss {n}", "title": f"Data intern {n}"} for n in range(4)]
    postings.write_text(json.dumps(rows))
    database = tmp_path / "medici.db"
    conn = connect(database)
    init_schema(conn)
    conn.close()

    def run(*more: str) -> int:
        out = str(tmp_path / "out")
        return command.main([str(postings), "--out", out, "--db", str(database), *more])

    run.out, run.database, run.postings = tmp_path / "out", database, postings
    return run


@pytest.fixture
def with_keys(setup, monkeypatch):
    """Every key set, and each provider's clients made up. Records the key each one was given."""
    given: dict[str, str] = {}
    for name, value in KEYS.items():
        keys.save(name, value)
    keys.create("opt_outs", opt_outs_exist=False)
    choice.save("gemini", None, ["gemini"])

    def load(where: str) -> Callable:
        found = [name for name in ("openai", "gemini") if name in where]
        name = found[0] if found else "anthropic"

        def make(*, api_key: str, model: str = "") -> object:
            given[name] = api_key
            client, search = rehearsal.clients(PROVIDERS[name])
            return client if model else search()

        return make

    monkeypatch.setattr("medici.model.providers._load", load)
    setup.given = given
    return setup


def read(run, name):
    return (run.out / name).read_text(encoding="utf-8")


def row(table: str, label: str) -> list[str]:
    line = next(line for line in table.splitlines() if line.startswith(label))
    return line[len(label) :].split()


def test_a_rehearsal_needs_no_key_and_compares_all_three(setup, capsys):
    assert setup("--rehearse") == 0
    table = read(setup, command.COUNTS)
    assert table.startswith("REHEARSAL")
    assert row(table, "Postings searched") == ["4", "4", "cannot"]
    assert row(table, "With a recruiter") == ["4", "4", "cannot"]
    assert row(table, "People proposed") == ["4", "4", "cannot"]
    assert row(table, "  dropped: not named in the quote") == ["0", "0", "cannot"]
    assert row(table, "Time for each") == ["0", "s", "0", "s", "cannot"]
    assert [cell[:4] for cell in row(table, "Estimated cost")] == ["US$0"] * 3
    assert "".join(row(table, "Emails that passed")) == "3of3" * 3
    assert "".join(row(table, "Resumes that passed")) == "3of3" * 3


def test_each_provider_gets_its_own_key_and_the_counts_are_shown(with_keys, capsys):
    assert with_keys() == 0
    assert with_keys.given == KEYS
    shown = capsys.readouterr().out
    assert read(with_keys, command.COUNTS) in shown
    assert "Stopping at US$1.50" in shown


@pytest.mark.privacy
def test_names_are_only_in_the_private_file_and_no_key_is_anywhere(with_keys, capsys):
    assert with_keys() == 0
    shown = "".join(capsys.readouterr()) + read(with_keys, command.COUNTS)
    page = read(with_keys, command.PRIVATE)
    assert NAME in page and NAME not in shown
    assert page.count("not confirmed by the company") == page.count(NAME + "</b>") > 0
    assert "PRIVATE, names real people" in shown
    assert "Oakmoss" not in read(with_keys, command.COUNTS)
    for value in KEYS.values():
        assert value not in shown + page


@pytest.mark.privacy
def test_someone_who_opted_out_is_not_counted_or_written(with_keys):
    conn = connect(with_keys.database)
    person = PersonKey(name=NAME, company="Oakmoss 0")
    opt_out_person(conn, person, key=suppression_key_from_env())
    conn.close()
    assert with_keys() == 0
    assert row(read(with_keys, command.COUNTS), "With a recruiter")[:2] == ["3", "3"]


@pytest.mark.privacy
def test_without_the_opt_out_list_no_name_is_written(with_keys, capsys):
    with_keys("--rehearse")
    assert (with_keys.out / command.PRIVATE).exists()
    with_keys.database.unlink()
    assert with_keys() == 0
    assert not (with_keys.out / command.PRIVATE).exists()
    assert "No names were written" in capsys.readouterr().out


@pytest.mark.privacy
def test_a_folder_inside_a_repository_is_refused(setup, tmp_path, capsys):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    with pytest.raises(SystemExit):
        setup("--rehearse", "--out", str(tmp_path / "repo" / "deep" / "er"))
    assert "names real people" in capsys.readouterr().err


def test_a_provider_with_no_key_or_agreement_is_left_out_and_named(setup, capsys):
    assert setup() == 1
    keys.save("gemini", KEYS["gemini"])
    assert setup() == 1
    shown = capsys.readouterr().out
    assert "OpenAI: no key" in shown
    assert "Gemini: read and accept its note" in shown


def test_only_listed_providers_can_be_named(setup):
    for wrong in ("local", "nobody", "openai,"):
        with pytest.raises(SystemExit):
            setup("--only", wrong)
    assert setup("--rehearse", "--only", "openai") == 0
    assert "Anthropic" not in read(setup, command.COUNTS)


def test_one_providers_failure_is_counted_and_said_once(with_keys, monkeypatch):
    class Broken:
        def search(self, _prompt, *, max_searches):
            raise ModelError("openai HTTP 429")

    real = PROVIDERS["openai"].__class__.build_search
    monkeypatch.setattr(
        PROVIDERS["openai"].__class__,
        "build_search",
        lambda self, key: Broken() if self.name == "openai" else real(self, key),
    )
    assert with_keys() == 0
    table = read(with_keys, command.COUNTS)
    assert row(table, "Failed")[:2] == ["0", "4"]
    assert table.count("OpenAI failed 4 times: openai HTTP 429") == 1


def test_a_cost_cap_stops_a_provider_and_says_so(with_keys, capsys):
    assert with_keys("--budget", "0.15") == 0  # five cents each: one search may cost four
    table = read(with_keys, command.COUNTS)
    assert "Anthropic stopped at its share of the cost cap." in table
    assert int(row(table, "Postings searched")[0]) < 4


def test_nothing_runs_past_the_cap():
    client, search = rehearsal.clients(PROVIDERS["openai"])
    result = measure(
        "openai",
        [Posting("Oakmoss", None, "Intern", None, None)],
        client=client,
        make_search=search,
        budget=budget_for("0.001", writing="openai", search="openai"),
        is_suppressed=lambda *_: False,
    )
    assert result.stopped and result.rows == [] and client.prompts == []
