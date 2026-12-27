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
from medici.model.client import TransportError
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
    for label in ("  emails refused", "  emails failed", "  resumes refused", "  resumes failed"):
        assert row(table, label) == ["0", "0", "0"]
    assert "UNFINISHED" not in table and "Unfinished" not in read(setup, command.PRIVATE)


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


# --- why writing was refused ----------------------------------------------------------------------


def _writer(monkeypatch, *, email=None, resume=None):
    """Make the rehearsal's writer say something else, or raise."""
    real = rehearsal._Writer.complete_json

    def write(self, prompt, schema):
        change = email if "subject" in schema["properties"] else resume
        answer = real(self, prompt, schema)
        return change(answer) if change else answer

    monkeypatch.setattr(rehearsal._Writer, "complete_json", write)


@pytest.mark.privacy
def test_refusals_are_counted_by_kind_and_never_quoted(setup, monkeypatch, capsys):
    def email(answer):
        return {**answer, "message": f"{answer['message']} I'm {NAME}, so let me reach out."}

    def resume(answer):
        return {**answer, "skills": [f"{NAME}lang", "Oakmossware"]}

    _writer(monkeypatch, email=email, resume=resume)
    assert setup("--rehearse", "--only", "openai") == 0
    table = read(setup, command.COUNTS)
    assert row(table, "Emails that passed") == row(table, "Resumes that passed") == "0 of 3".split()
    assert row(table, "  emails refused") == row(table, "  resumes refused") == ["3"]
    assert row(table, "    email: stock phrase") == ["3"]
    assert row(table, "    email: unknown name, tool or date") == ["3"]
    assert row(table, "    resume: unknown tool") == ["3"]  # once for each resume
    shown = table + "".join(capsys.readouterr())
    for text in (*NAME.split(), "reach out", "Oakmoss", "Data intern"):
        assert text not in shown


@pytest.mark.parametrize(
    ("error", "kind"),
    [
        (TransportError("openai HTTP 500"), "service or network"),
        (ModelError("model returned invalid JSON twice"), "no usable answer"),
    ],
)
def test_a_failure_is_not_a_refusal(setup, monkeypatch, error, kind):
    def fail(_answer):
        raise error

    _writer(monkeypatch, resume=fail)
    assert setup("--rehearse", "--only", "gemini") == 0
    table = read(setup, command.COUNTS)
    assert row(table, "  resumes failed") == ["3"] and row(table, "  resumes refused") == ["0"]
    assert row(table, f"    resume: {kind}") == ["3"]
    assert str(error) not in table


# --- a run that is stopped partway ----------------------------------------------------------------


class _Stop:
    """Raises on the given call, as Ctrl+C or a crash would."""

    def __init__(self, at: int, error: type[BaseException]) -> None:
        self.left, self.error = at, error

    def __call__(self, answer):
        self.left -= 1
        if self.left == 0:
            raise self.error
        return answer


def test_a_run_stopped_while_writing_keeps_what_was_finished(setup, monkeypatch, capsys):
    _writer(monkeypatch, resume=_Stop(5, KeyboardInterrupt))  # the second of the second provider
    assert setup("--rehearse") == 130
    table = read(setup, command.COUNTS)
    assert table.startswith("REHEARSAL") and "UNFINISHED" in table
    assert row(table, "Postings searched") == ["4", "4"]
    assert "".join(row(table, "Emails that passed")) == "3of3" + "2of2"
    assert "".join(row(table, "Resumes that passed")) == "3of3" + "1of1"
    page = read(setup, command.PRIVATE)
    assert "Unfinished" in page and page.count(NAME + "</b>") == 8
    assert "UNFINISHED" in capsys.readouterr().out


def test_a_crash_while_searching_keeps_the_postings_before_it(setup, monkeypatch):
    stop = _Stop(3, RuntimeError)
    real = rehearsal._Search.search
    monkeypatch.setattr(rehearsal._Search, "search", lambda *a, **k: stop(real(*a, **k)))
    with pytest.raises(RuntimeError):
        setup("--rehearse")
    table = read(setup, command.COUNTS)
    assert "UNFINISHED" in table and row(table, "Postings searched") == ["2"]
    page = read(setup, command.PRIVATE)
    assert page.count(NAME + "</b>") == 2 and page.count("Not searched.") == 2
    assert "Nobody." not in page


def test_files_are_saved_after_every_piece(setup, monkeypatch):
    seen = []
    real = command.counts

    def watched(results, spent):
        one = results[-1]
        seen.append((len(one.rows), one.emails.total(), one.resumes.total()))
        return real(results, spent)

    monkeypatch.setattr(command, "counts", watched)
    assert setup("--rehearse", "--only", "openai") == 0
    pieces = [(1, 0, 0), (2, 0, 0), (3, 0, 0), (4, 0, 0), (4, 1, 0), (4, 1, 1), (4, 2, 1)]
    assert list(dict.fromkeys(seen)) == [*pieces, (4, 2, 2), (4, 3, 2), (4, 3, 3)]


@pytest.mark.privacy
def test_a_partial_page_leaves_out_who_opted_out_and_the_counts_name_nobody(
    with_keys, monkeypatch, capsys
):
    conn = connect(with_keys.database)
    person = PersonKey(name=NAME, company="Oakmoss 0")
    opt_out_person(conn, person, key=suppression_key_from_env())
    conn.close()
    _writer(monkeypatch, email=_Stop(1, KeyboardInterrupt))
    assert with_keys("--only", "openai") == 130
    page, table = read(with_keys, command.PRIVATE), read(with_keys, command.COUNTS)
    assert "Unfinished" in page and page.count(NAME + "</b>") == 3
    shown = table + "".join(capsys.readouterr())
    assert NAME not in shown and "Oakmoss" not in table
    assert not any(value in shown + page for value in KEYS.values())


@pytest.mark.privacy
def test_without_the_opt_out_list_no_partial_page_is_written_and_an_old_one_goes(
    with_keys, monkeypatch
):
    with_keys("--rehearse")
    with_keys.database.unlink()
    _writer(monkeypatch, email=_Stop(1, KeyboardInterrupt))
    assert with_keys("--only", "openai") == 130
    assert "UNFINISHED" in read(with_keys, command.COUNTS)
    assert [path.name for path in with_keys.out.iterdir()] == [command.COUNTS]


@pytest.mark.privacy
def test_a_save_that_fails_does_not_end_a_paid_run_or_leave_names_behind(
    setup, monkeypatch, capsys
):
    """On Windows a file that another program has open cannot be replaced."""
    real, failures = command.os.replace, [PermissionError] * 3

    def replace(source, target):
        if failures:
            raise failures.pop()
        real(source, target)

    monkeypatch.setattr(command.os, "replace", replace)
    assert setup("--rehearse", "--only", "openai") == 0
    assert "UNFINISHED" not in read(setup, command.COUNTS)
    assert {path.name for path in setup.out.iterdir()} == {command.COUNTS, command.PRIVATE}
    assert capsys.readouterr().out.count("could not be saved") == 1

    def never(_source, _target):
        raise PermissionError

    monkeypatch.setattr(command.os, "replace", never)
    assert setup("--rehearse", "--only", "openai") == 1
    shown = capsys.readouterr().out
    assert "Emails that passed" in shown and NAME not in shown  # the counts are on the screen
    assert {path.name for path in setup.out.iterdir()} == {command.COUNTS, command.PRIVATE}


def test_a_script_is_refused_with_the_format(setup, tmp_path, capsys):
    script = tmp_path / "run_test.py"
    script.write_text("raise SystemExit('ran')")
    assert command.main([str(script), "--rehearse", "--out", str(tmp_path / "out")]) == 1
    assert '[{"company": "...", "title": "..."}]' in capsys.readouterr().err
    assert "run_test" not in command.build_parser().format_help()


def test_a_provider_that_could_afford_nothing_is_still_in_the_table(setup):
    assert setup("--rehearse", "--budget", "0.0001") == 0
    table = read(setup, command.COUNTS)
    for label in ("Anthropic", "OpenAI", "Gemini"):
        assert f"{label} stopped at its share of the cost cap." in table
    assert "UNFINISHED" not in table
