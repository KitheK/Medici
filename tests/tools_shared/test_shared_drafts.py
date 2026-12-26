"""E18-1: an email and a resume, saved in Medici and never sent."""

from __future__ import annotations

import pytest

from medici.api.schemas import parse_resume_draft
from medici.batch.budget import Budget
from medici.model.client import ModelError
from medici.tools import NeedsConfirmation, ToolProblem
from tests.drafts.draft_samples import GOOD, SUBJECT, answer
from tests.tools_shared.workbench import NAME, RESUME, SIGN_OFF, Bench, someone, told


@pytest.fixture
def role(bench):
    bench.save_facts()
    return bench.role(someone("Tobias Wrenfield", label="team", role_text="Software Engineer"))


def _to(bench, role_id):
    return {"role_id": role_id, "person_id": bench.people(role_id)[0].id}


def test_an_email_is_saved_with_the_users_name_and_returned_without(bench, role):
    found = bench.run("draft_email", **_to(bench, role))
    assert found["email"] == {
        "subject": SUBJECT,
        "body": f"Hi Tobias,\n\n{GOOD}\n\nThanks,\n[your name]",
    }
    assert "Nothing was sent" in found["note"]
    kept = bench.draft(role, "email")
    assert kept["body"] == f"Hi Tobias,\n\n{GOOD}\n\n{SIGN_OFF}\n{NAME}"
    assert set(kept) == {"subject", "body", "person_id"}
    assert bench.budget.spent.model_calls == 1


def test_a_resume_is_saved_as_the_web_app_saves_it_and_returned_without_a_heading(bench, role):
    found = bench.run("make_resume", role_id=role)
    kept = bench.draft(role, "resume")
    assert kept == parse_resume_draft(kept)  # every field the editor knows, and no other
    assert kept["experience"][0]["bullets"] == RESUME["experience"][0]["bullets"]
    assert found["text"].startswith(
        "EDUCATION\nNorth Example University, BSc Computer Science, 2028\n\nEXPERIENCE\n"
        "Loominary Labs, Developer Intern, May 2026 -- Aug 2026, Sampleville\n- Built a Python"
    )
    assert found["text"].endswith("SKILLS\nPython, Git")
    assert "link" not in told(found["resume"])


CASES = [("draft_email", "email"), ("make_resume", "resume")]


@pytest.mark.parametrize(("name", "kind"), CASES)
def test_a_draft_is_replaced_only_after_a_yes(bench, role, name, kind):
    arguments = _to(bench, role) if kind == "email" else {"role_id": role}
    bench.save_draft(role, kind, {"mine": 1})
    asked = bench.run(name, **arguments)
    assert isinstance(asked, NeedsConfirmation)
    assert "\u201cSoftware Engineer Intern\u201d at Quillmark" in asked.question
    assert "Drafts" in asked.where and bench.model.prompts == []
    # The user edits it before they say yes: that is another draft than the one asked about.
    bench.save_draft(role, kind, {"mine": 2})
    again = bench.tools[name].run(arguments, True, digest=asked.digest)
    assert isinstance(again, NeedsConfirmation)
    assert bench.draft(role, kind) == {"mine": 2} and bench.model.prompts == []
    assert bench.agree(name, **arguments)["status"] == "saved"
    assert bench.draft(role, kind) != {"mine": 2}


@pytest.mark.parametrize("before", [None, {"mine": 1}])
@pytest.mark.parametrize(("name", "kind"), CASES)
def test_a_draft_changed_while_the_model_writes_is_kept(bench, role, name, kind, before):
    arguments = _to(bench, role) if kind == "email" else {"role_id": role}
    if before:
        bench.save_draft(role, kind, before)
    bench.model.meanwhile = lambda: bench.save_draft(role, kind, {"mine": 2})
    call = bench.agree if before else bench.run
    assert isinstance(call(name, **arguments), NeedsConfirmation)
    assert bench.draft(role, kind) == {"mine": 2}


def test_nothing_is_saved_when_the_facts_were_deleted_meanwhile(bench, role):
    from medici.profile.data import delete_facts

    def delete():
        with bench.open() as conn:
            delete_facts(conn)

    bench.model.meanwhile = delete
    with pytest.raises(ToolProblem, match="own facts"):
        bench.run("make_resume", role_id=role)
    assert bench.draft(role, "resume") is None


def test_someone_who_opts_out_while_the_model_writes_gets_no_email(bench, role):
    to = _to(bench, role)
    bench.model.meanwhile = lambda: bench.opt_out(name="Tobias Wrenfield", company="Quillmark")
    with pytest.raises(ToolProblem, match="no such person"):
        bench.run("draft_email", **to)
    assert bench.draft(role, "email") is None


def test_an_email_needs_someone_of_that_role(bench, role):
    other = bench.role(someone())
    with pytest.raises(ToolProblem, match="no such person"):
        bench.run("draft_email", role_id=role, person_id=bench.people(other)[0].id)


@pytest.mark.parametrize("name", ["draft_email", "make_resume"])
def test_what_stops_a_draft_is_said_plainly(bench, name):
    role = bench.role(someone())
    arguments = _to(bench, role) if name == "draft_email" else {"role_id": role}
    with pytest.raises(ToolProblem, match="own facts"):
        bench.run(name, **arguments)
    bench.save_facts()
    bench.model.email = answer("I love Marisol Quenby and wren.talbot@mail.example.test!")
    bench.model.resume = {**RESUME, "skills": ["Astrology"]}
    with pytest.raises(ToolProblem, match="broke one of Medici's rules") as caught:
        bench.run(name, **arguments)
    assert "Marisol" not in str(caught.value) and "Astrology" not in str(caught.value)
    assert caught.value.__context__ is None and caught.value.__cause__ is None
    bench.model.email = bench.model.resume = ModelError("sk-invented")
    with pytest.raises(ToolProblem, match="did not give a usable answer") as caught:
        bench.run(name, **arguments)
    assert "invented" not in str(caught.value)


@pytest.mark.parametrize("name", ["draft_email", "make_resume"])
def test_a_spent_budget_stops_a_draft(tmp_path, name):
    bench = Bench(tmp_path / "medici.db", budget=Budget("0.000001"))
    bench.save_facts()
    role = bench.role(someone())
    arguments = _to(bench, role) if name == "draft_email" else {"role_id": role}
    with pytest.raises(ToolProblem, match="spending limit"):
        bench.run(name, **arguments)
    assert bench.model.prompts == []


def test_without_a_provider_it_says_so(bench, role, monkeypatch):
    from medici.tools import build
    from tests.batch.batch_fixture import NOW
    from tests.tools_shared.workbench import KEY

    monkeypatch.setenv("MEDICI_SUPPRESSION_KEY", KEY.decode())
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("MEDICI_MODEL_PROVIDER", raising=False)
    tools = build(bench.open, now=lambda: NOW, budget=bench.budget, opt_out_key=lambda: KEY)
    for name in ("make_resume", "find_people"):
        empty = bench.brightloom() if name == "find_people" else role
        with pytest.raises(ToolProblem, match="No AI provider is ready"):
            tools[name].run({"role_id": empty})
