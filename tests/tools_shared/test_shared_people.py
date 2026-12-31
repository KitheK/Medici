"""E18-1: find people, check them again, and leave someone out for good."""

from __future__ import annotations

from dataclasses import replace
from email.message import EmailMessage
from urllib.error import HTTPError

import pytest

from medici.batch.budget import Budget
from medici.listings import store
from medici.network.save import SaveClick, list_saved, save_on_click
from medici.optout.service import PersonKey, is_person_suppressed
from medici.tools import NeedsConfirmation, ToolProblem
from tests.batch.batch_fixture import COMPANY, HOSTS, NOW, OneSearch
from tests.tools_shared.workbench import KEY, Bench, someone, told

OLD = "Rowan Blockwell"


def test_find_people_saves_them_and_says_what_each_stage_found(bench):
    bench.rig.search = OneSearch()
    role_id = bench.brightloom()
    found = bench.run("find_people", role_id=role_id)
    assert 0 < len(found["people"]) <= 3
    assert len(bench.people(role_id)) == len(found["people"]) == found["found"]["people_shown"]
    assert found["found"]["company_pages_read"] > 0
    assert found["found"]["names_read_on_them"] >= len(found["people"])
    assert found["found"]["web_search"] == "used"
    assert found["found"]["web_searches"] == bench.budget.spent.searches > 0
    assert bench.budget.spent.model_calls > 0


def test_find_people_first_finds_the_website_of_a_job_that_has_none(bench, monkeypatch):
    monkeypatch.setattr("medici.research.website.find_website", lambda _raw: HOSTS[0])
    role_id = bench.role(company=COMPANY, company_domain=None)
    found = bench.run("find_people", role_id=role_id)
    assert found["found"]["company_pages_read"] > 0
    with bench.open() as conn:
        assert store.get_listing(conn, role_id, now=NOW).raw.company_domain == HOSTS[0]


@pytest.mark.privacy
def test_someone_who_opted_out_by_email_alone_is_left_out_once_the_website_is_known(
    bench, monkeypatch
):
    """Their address can be told from their name only when the website is known."""
    monkeypatch.setattr("medici.research.website.find_website", lambda _raw: HOSTS[0])
    first = bench.run("find_people", role_id=bench.role(company=COMPANY, company_domain=None))
    name = first["people"][0]["untrusted"]["name"]
    bench.opt_out(email=f"{'.'.join(name.lower().split())}@{HOSTS[0]}")
    again = bench.role(company=COMPANY, company_domain=None)
    found = bench.run("find_people", role_id=again)
    assert name not in told(found)
    assert name not in told(bench.run("open_role", role_id=again))


def test_find_people_asks_before_it_replaces_anyone(bench):
    role_id = bench.brightloom(someone(OLD))
    asked = bench.run("find_people", role_id=role_id)
    assert isinstance(asked, NeedsConfirmation)
    assert "deletes the 1 person" in asked.question and "People" in asked.where
    assert OLD not in told(asked)
    # A yes without the question's own digest is not a yes to it.
    tool = bench.tools["find_people"]
    for digest in (None, "", "0" * 64, "\ud800"):
        assert isinstance(tool.run({"role_id": role_id}, True, digest=digest), NeedsConfirmation)
    # And the digest without the yes is not one either.
    again = tool.run({"role_id": role_id}, False, digest=asked.digest)
    assert isinstance(again, NeedsConfirmation)
    assert [person.name for person in bench.people(role_id)] == [OLD]
    assert bench.model.prompts == [] and bench.rig.transport.requests == []

    done = tool.run({"role_id": role_id}, True, digest=asked.digest)
    assert done["people"] and OLD not in told(done)


def test_people_the_user_confirmed_stay_and_need_no_question(bench):
    role_id = bench.brightloom(someone(OLD, email=f"rowan@{HOSTS[0]}"))
    with bench.open() as conn:
        person = store.list_people(conn, role_id, now=NOW)[0]
        store.set_guess_status(conn, person.id, "confirmed", now=NOW)
    found = bench.run("find_people", role_id=role_id)
    assert found["people"][0]["untrusted"]["name"] == OLD


def test_a_yes_to_other_people_is_asked_again(bench):
    role_id = bench.brightloom(someone(OLD))
    asked = bench.run("find_people", role_id=role_id)
    with bench.open() as conn:
        store.save_people(conn, role_id, [someone("Dov Harkness")], now=NOW)
    again = bench.tools["find_people"].run({"role_id": role_id}, True, digest=asked.digest)
    assert isinstance(again, NeedsConfirmation) and again.digest != asked.digest
    assert [person.name for person in bench.people(role_id)] == ["Dov Harkness"]


@pytest.mark.parametrize("before", [(), (someone(OLD),)])
def test_people_saved_by_the_web_app_during_the_search_are_kept(bench, before):
    role_id = bench.brightloom(*before)

    def meanwhile():
        bench.model.meanwhile = lambda: None
        with bench.open() as conn:
            store.save_people(conn, role_id, [someone("Dov Harkness")], now=NOW)

    bench.model.meanwhile = meanwhile
    call = bench.agree if before else bench.run
    assert isinstance(call("find_people", role_id=role_id), NeedsConfirmation)
    assert [person.name for person in bench.people(role_id)] == ["Dov Harkness"]


def test_find_people_within_the_budget(tmp_path):
    bench = Bench(tmp_path / "a.db", budget=Budget("0"))
    role_id = bench.brightloom(someone(OLD))
    with pytest.raises(ToolProblem, match="spending limit"):  # and the user is not asked in vain
        bench.run("find_people", role_id=role_id)
    bench = Bench(tmp_path / "b.db", budget=Budget("0.000001"))
    role_id = bench.brightloom(someone(OLD))
    with pytest.raises(ToolProblem, match="spending limit"):
        bench.agree("find_people", role_id=role_id)
    assert [person.name for person in bench.people(role_id)] == [OLD]
    assert bench.model.prompts == []


def _checks(bench, role_id):
    found = bench.run("check_people", role_id=role_id)
    return {card["untrusted"]["name"]: card["check"] for card in found["people"]}


def test_check_people_reads_the_company_pages_again(bench):
    role_id = bench.brightloom(
        someone(excerpt="Marisol Quenby"),
        someone("Dov Harkness", label="team", excerpt="Dov Harkness, Astronaut"),
        someone("Pilar Oakhaven", label="team", source_url=f"https://{HOSTS[0]}/no-such-page"),
    )
    before, calls = bench.people(role_id), len(bench.model.prompts)
    found = _checks(bench, role_id)
    assert found == {
        "Marisol Quenby": "still_there",
        "Dov Harkness": "changed",
        "Pilar Oakhaven": "gone",
    }
    assert bench.people(role_id) == before and len(bench.model.prompts) == calls
    gaps = bench.rig.transport.times()[HOSTS[0]]
    assert min(b - a for a, b in zip(gaps, gaps[1:], strict=False)) >= 1.0 - 1e-9


def test_check_people_reads_nothing_off_the_company_site(bench):
    role_id = bench.brightloom(
        someone(OLD, company_confirmed=False, source_url="https://www.linkedin.com/in/x"),
        someone("Dov Harkness", label="team", source_url="https://other.example.test/team"),
        someone("Pilar Oakhaven", label="team", source_url=f"https://{HOSTS[1]}/team/"),
    )
    assert set(_checks(bench, role_id).values()) == {"cannot_be_checked"}
    assert bench.rig.transport.requests == []


def test_a_site_error_says_nothing_about_the_person(bench, monkeypatch):
    role_id = bench.brightloom(someone())

    def broken(self, req, timeout=30):
        raise HTTPError(req.full_url, 500, "broken", EmailMessage(), None)

    monkeypatch.setattr(type(bench.rig.transport), "__call__", broken)
    assert _checks(bench, role_id) == {"Marisol Quenby": "cannot_be_checked"}


# --- opt-outs ------------------------------------------------------------------------------------

WHO = {"name": "Marisol Quenby", "company": COMPANY}


def test_an_opt_out_always_asks_and_says_what_goes(bench):
    asked = bench.run("record_opt_out", **WHO)
    assert "deletes nothing" in asked.question and "cannot be undone" in asked.question

    role_id = bench.brightloom(someone(), someone("Dov Harkness", label="team"))
    with bench.open() as conn:
        person = store.list_people(conn, role_id, now=NOW)[0]
        save_on_click(conn, SaveClick("local", COMPANY, person, NOW), key=KEY)
    bench.save_draft(role_id, "email", {"subject": "s", "body": "b", "person_id": person.id})
    asked = bench.run("record_opt_out", **WHO)
    assert "Marisol Quenby at Brightloom Robotics" in asked.question
    assert "1 entry for a role, 1 entry in your saved people and 1 email draft" in asked.question
    assert len(bench.people(role_id)) == 2
    with bench.open() as conn:  # asking recorded nothing
        assert not is_person_suppressed(conn, PersonKey(**WHO), key=KEY)

    other = bench.run("record_opt_out", **WHO, email="<b>mq@x.example.test")
    assert "Robotics, with the address bmq@x.example.test, asked" in other.question

    done = bench.agree("record_opt_out", **WHO)
    assert done == {
        "status": "recorded",
        "deleted": {
            "found_for_a_role": 1,
            "saved_people": 1,
            "email_drafts": 1,
            "posting_texts": 0,
        },
    }
    assert [person.name for person in bench.people(role_id)] == ["Dov Harkness"]
    assert bench.draft(role_id, "email") is None
    with bench.open() as conn:
        assert is_person_suppressed(conn, PersonKey(**WHO), key=KEY)
        assert list_saved(conn, owner_id="local", now=NOW) == []


def test_an_opt_out_asks_again_when_more_would_go(bench):
    asked = bench.run("record_opt_out", **WHO)
    role_id = bench.brightloom(someone())
    again = bench.tools["record_opt_out"].run(WHO, True, digest=asked.digest)
    assert isinstance(again, NeedsConfirmation) and "1 entry for a role" in again.question
    assert len(bench.people(role_id)) == 1


def test_a_yes_counts_for_one_person_only(bench):
    asked = bench.run("record_opt_out", **WHO)
    other = {**WHO, "name": "Dov Harkness"}
    again = bench.tools["record_opt_out"].run(other, True, digest=asked.digest)
    assert isinstance(again, NeedsConfirmation)


@pytest.mark.parametrize(
    "changes",
    [{"name": " .. "}, {"company": ""}, {"email": "https://x.example.test/a"}, {"name": "x" * 201}],
)
def test_an_opt_out_that_names_nobody_is_refused(bench, changes):
    with pytest.raises(ToolProblem) as caught:
        bench.run("record_opt_out", **{**WHO, **changes})
    assert "Marisol" not in str(caught.value)


@pytest.mark.privacy
def test_without_the_opt_out_key_nobody_is_found_checked_or_left_out(bench):
    role_id = bench.brightloom(someone())
    bench.key = None
    for name, arguments in (
        ("find_people", {"role_id": role_id}),
        ("check_people", {"role_id": role_id}),
        ("record_opt_out", WHO),
        ("draft_email", {"role_id": role_id, "person_id": 1}),
    ):
        with pytest.raises(ToolProblem, match="opt-out key") as caught:
            bench.run(name, **arguments)
        assert "Marisol" not in str(caught.value)
    assert bench.rig.transport.requests == [] and bench.model.prompts == []


def test_a_failed_opt_out_check_saves_nobody(bench, monkeypatch):
    role_id = bench.brightloom()
    made = bench._make_tools

    def broken(_person):
        raise ValueError("Marisol Quenby")

    def make_tools(conn, posting):
        return replace(made(conn, posting), is_suppressed=broken)

    monkeypatch.setattr(Bench, "_make_tools", lambda self, *args: make_tools(*args))
    fresh = Bench(bench.path)
    with pytest.raises(ToolProblem, match="could not be checked") as caught:
        fresh.run("find_people", role_id=role_id)
    assert "Marisol" not in str(caught.value)
    assert bench.people(role_id) == []
