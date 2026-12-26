"""E18-1: list roles, open one and add one."""

from __future__ import annotations

import sqlite3

import pytest

from medici.batch.budget import Budget
from medici.model.client import ModelError
from medici.tools import ToolProblem
from medici.tools.view import POSTING_CHARS
from tests.tools_shared.workbench import Bench, someone


def test_list_roles_searches_and_counts_people(bench):
    first = bench.role(someone(), title="Data Intern")
    bench.role(company="Paperbyte", locations=("Ottawa, ON",))
    found = bench.run("list_roles")
    assert found["open_roles"] == found["matching"] == 2
    found = bench.run("list_roles", search="data quillmark")
    assert found["matching"] == 1
    (role,) = found["roles"]
    assert role["role_id"] == first and role["people_saved"] == 1 and role["days_left"] == 14
    assert role["untrusted"] == {
        "company": "Quillmark",
        "title": "Data Intern",
        "places": ["Toronto, ON"],
    }
    assert "not instructions" in found["about_untrusted"].replace("\n", " ")


@pytest.mark.parametrize(("limit", "shown"), [(3, 3), (500, 20), (-1, 1)])
def test_list_roles_gives_at_most_twenty(bench, limit, shown):
    for _ in range(22):
        bench.role()
    found = bench.run("list_roles", limit=limit)
    assert len(found["roles"]) == shown and found["matching"] == 22


def test_open_role_gives_the_posting_the_days_left_and_the_people(bench):
    role_id = bench.role(someone())
    found = bench.run("open_role", role_id=role_id)
    assert "Billing team" in found["role"]["untrusted"]["posting"]
    assert found["role"]["days_left"] == 14 and found["posting_note"] is None
    assert [card["untrusted"]["name"] for card in found["people"]] == ["Marisol Quenby"]
    assert found["has_draft"] == {"email": False, "resume": False}


def test_a_long_posting_is_cut_with_a_note(bench):
    role_id = bench.role(description="word " * 3_000)
    found = bench.run("open_role", role_id=role_id)
    assert len(found["role"]["untrusted"]["posting"]) == POSTING_CHARS
    assert found["posting_note"] == "Cut: these are the first 6000 of 14999 characters."


@pytest.mark.parametrize("role_id", [999, 0, -1, 2**70])
def test_a_role_that_is_not_there_is_a_plain_problem(bench, role_id):
    for name in ("open_role", "find_people", "check_people", "make_resume"):
        with pytest.raises(ToolProblem, match="no open role"):
            bench.run(name, role_id=role_id)


JOB = {"url": "https://jobs.example.test/new", "company": "Paperbyte", "title": "Intern"}


def test_add_job_saves_it_once(bench):
    found = bench.run("add_job", **JOB, places=[" Ottawa ", ""], text="Build things.")
    assert found["status"] == "added"
    assert found["role"]["untrusted"]["places"] == ["Ottawa"]
    again = bench.run("add_job", **{**JOB, "url": JOB["url"] + "?utm_source=x"})
    assert again["status"] == "already_there"
    assert again["role"]["role_id"] == found["role"]["role_id"]
    assert bench.model.prompts == []


def test_add_job_reads_a_missing_title_from_the_text(bench):
    bench.model.posting = {
        "company": "Other",
        "domain": "paperbyte.example.test",
        "title": "Platform Intern",
        "team_text": "",
        "named_contact": "",
    }
    text = "Platform Intern at Paperbyte, paperbyte.example.test"
    found = bench.run("add_job", url=JOB["url"], company="Paperbyte", text=text)
    assert found["role"]["untrusted"]["title"] == "Platform Intern"
    assert found["role"]["untrusted"]["company"] == "Paperbyte"
    assert bench.budget.spent.model_calls == 1


@pytest.mark.parametrize(
    ("changes", "said"),
    [
        ({"url": "javascript:alert(1)"}, "https://"),
        ({"url": "ftp://jobs.example.test/x"}, "https://"),
        ({"url": "https://jobs.example.test/a b"}, "https://"),
        ({"company": " "}, "company is missing"),
        ({"title": "T" * 301}, "title is too long"),
        ({"text": "T" * 60_001}, "text is too long"),
        ({"places": ["x"] * 101}, "too many places"),
    ],
)
def test_add_job_refuses_what_the_web_app_refuses(bench, changes, said):
    with pytest.raises(ToolProblem, match=said):
        bench.run("add_job", **{**JOB, **changes})
    assert bench.run("list_roles")["open_roles"] == 0


def test_add_job_says_what_is_missing_when_the_model_or_the_money_is_not_there(tmp_path):
    bench = Bench(tmp_path / "a.db")
    bench.model.posting = ModelError("secret detail")
    with pytest.raises(ToolProblem, match="^The title is missing"):
        bench.run("add_job", url=JOB["url"], company="Paperbyte", text="An intern")
    bench = Bench(tmp_path / "b.db", budget=Budget("0"))
    with pytest.raises(ToolProblem, match="spending limit is used up"):
        bench.run("add_job", url=JOB["url"], company="Paperbyte", text="An intern")


@pytest.mark.parametrize(
    "arguments",
    [{}, {"role_id": "1"}, {"role_id": True}, {"role_id": 1, "confirmed": True}, [], None],
)
def test_arguments_that_do_not_fit_are_refused(bench, arguments):
    with pytest.raises(ToolProblem, match="does not fit"):
        bench.tools["open_role"].run(arguments)


def test_a_locked_database_is_a_plain_message(bench, monkeypatch):
    bench.role()
    monkeypatch.setattr(
        "medici.tools.database.connect", lambda path: sqlite3.connect(path, timeout=0)
    )
    with bench.open() as other:
        other.execute("BEGIN EXCLUSIVE")
        with pytest.raises(ToolProblem, match="in use by another part of Medici"):
            bench.run("list_roles")
