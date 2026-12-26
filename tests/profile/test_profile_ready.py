"""The ready list names each missing field."""

from __future__ import annotations

import pytest

from medici.profile.ready import ready
from medici.resume.schema.facts import (
    ContactFact,
    EmployerFact,
    ProjectFact,
    SchoolFact,
    UserFacts,
)
from medici.settings.choice import Choice

SET = {"anthropic": "set", "opt_outs": "set"}
ME = ContactFact("Wren Talbot-Ashe", email="wren@example.test")
SCHOOL = SchoolFact("Fernhill College", degree="BSc", end="2028")
PROJECT = ProjectFact("Tidepool", bullets=("Wrote a queue",))


def missing(facts, keys=SET, choice=None):
    lines = ready(facts, keys, choice)
    assert [line["for"] for line in lines] == ["people", "emails", "resume"]
    for line in lines:
        assert all(need["message"] for need in line["missing"])
    return {
        line["for"]: [(need["section"], need["field"]) for need in line["missing"]]
        for line in lines
    }


def test_nothing_entered_names_everything():
    assert missing(None, {"anthropic": "not_set", "opt_outs": "not_set"}) == {
        "people": [("keys", "anthropic"), ("keys", "opt_outs")],
        "emails": [("keys", "anthropic"), ("about", "name"), ("education", ""), ("projects", "")],
        "resume": [
            ("keys", "anthropic"),
            ("about", "name"),
            ("about", "email"),
            ("education", ""),
            ("experience", ""),
        ],
    }


def needs(choice, **keys):
    """What the keys and the choice still need, for a profile that is otherwise full."""
    facts = UserFacts((), (SCHOOL,), (), projects=(PROJECT,), contact=ME)
    states = {**dict.fromkeys(("anthropic", "openai", "gemini"), "not_set"), "opt_outs": "set"}
    return missing(facts, {**states, **keys}, choice)


def test_only_the_keys_of_the_chosen_providers_are_asked_for():
    openai, anthropic = ("keys", "openai"), ("keys", "anthropic")
    assert needs(Choice("openai", "openai")) == {
        "people": [openai], "emails": [openai], "resume": [openai]
    }  # fmt: skip
    assert needs(Choice("openai", "anthropic")) == {
        "people": [openai, anthropic], "emails": [openai], "resume": [openai]
    }  # fmt: skip
    assert needs(Choice("openai", None), openai="set", anthropic="not_set") == {
        "people": [], "emails": [], "resume": []
    }  # fmt: skip
    line = ready(None, {"opt_outs": "set"}, Choice("openai", None))[0]
    assert [need["message"] for need in line["missing"]] == ["Add your OpenAI key"]


def test_a_note_that_was_not_accepted_is_asked_for():
    chosen = Choice("gemini", None, source="terminal")
    assert needs(chosen, gemini="set")["emails"] == [("keys", "writing")]
    assert needs(chosen)["emails"] == [("keys", "writing"), ("keys", "gemini")]
    agreed = Choice("gemini", None, frozenset({"gemini"}))
    assert needs(agreed, gemini="set")["emails"] == []


@pytest.mark.privacy
def test_a_provider_the_terminal_names_wrongly_is_not_repeated():
    lines = ready(None, SET, Choice("pasted-secret", "pasted-secret", source="terminal"))
    assert "pasted-secret" not in str(lines)
    fields = [need["field"] for need in lines[0]["missing"]]
    assert fields == ["writing", "search"]
    assert needs(Choice("local", None, source="terminal"))["emails"] == []  # set up elsewhere


def test_a_full_profile_is_ready():
    facts = UserFacts((), (SCHOOL,), (), projects=(PROJECT,), contact=ME)
    assert missing(facts) == {"people": [], "emails": [], "resume": []}


def test_a_lost_opt_out_key_is_still_missing_and_says_so():
    line = ready(None, {"anthropic": "set", "opt_outs": "lost"})[0]
    assert [need["field"] for need in line["missing"]] == ["opt_outs"]
    assert "old key" in line["missing"][0]["message"]


def test_emails_need_a_school_or_job_and_one_thing_done():
    def emails(**facts):
        base = {"employers": (), "schools": (), "tools": ()}
        return missing(UserFacts(**{**base, "contact": ME, **facts}))["emails"]

    assert emails(schools=(SCHOOL,)) == [("projects", "")]
    assert emails(schools=(SCHOOL,), tools=("Go",)) == []
    assert emails(employers=(EmployerFact("Oakmoss Labs"),)) == [("projects", "")]
    assert emails(employers=(EmployerFact("Oakmoss Labs", bullets=("Did it",)),)) == []
    assert emails(projects=(ProjectFact("Tidepool"),)) == [("education", "")]


def test_a_resume_names_the_fields_of_the_school_nearest_to_complete():
    def resume(*schools):
        facts = UserFacts((), schools, (), projects=(PROJECT,), contact=ME)
        return missing(facts)["resume"]

    bare, no_date = SchoolFact("One School"), SchoolFact("Two School", degree="BSc")
    assert resume(bare) == [("education", "0.degree"), ("education", "0.end")]
    assert resume(bare, no_date) == [("education", "1.end")]
    assert resume(bare, no_date, SCHOOL) == []


def test_a_phone_is_enough_and_a_job_needs_a_point():
    me = ContactFact("Wren Talbot-Ashe", phone="+1 555 0100")
    facts = UserFacts((EmployerFact("Oakmoss Labs"),), (SCHOOL,), (), contact=me)
    assert missing(facts)["resume"] == [("experience", "0.bullets")]
