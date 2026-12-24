"""What each part of Medici still needs from the user, as in the table in docs/frontend-plan.md."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from medici.resume.schema.facts import ContactFact, UserFacts

Need = dict[str, str]

_KEY_MESSAGES = {
    ("anthropic", "not_set"): "Add your Anthropic key",
    ("opt_outs", "not_set"): "Create the opt-out key",
    ("opt_outs", "lost"): "The opt-out key is missing. Put the old key back",
}


def ready(facts: UserFacts | None, keys: Mapping[str, str]) -> list[dict[str, Any]]:
    """`keys` gives the state of each key: set, not_set or lost."""
    facts = facts or UserFacts((), (), ())
    contact = facts.contact or ContactFact(name="")
    anthropic, opt_outs = _key("anthropic", keys), _key("opt_outs", keys)
    email = [*anthropic, *_name(contact), *_background(facts), *_work(facts)]
    return [
        {"for": "people", "missing": [*anthropic, *opt_outs]},
        {"for": "emails", "missing": email},
        {"for": "resume", "missing": resume_needs(facts)},
    ]


def resume_needs(facts: UserFacts | None) -> list[Need]:
    facts = facts or UserFacts((), (), ())
    contact = facts.contact or ContactFact(name="")
    reach = (
        []
        if contact.email or contact.phone
        else [_need("about", "email", "Enter an email or a phone number")]
    )
    return [*_name(contact), *reach, *_school(facts), *_points(facts)]


def _name(contact: ContactFact) -> list[Need]:
    return [] if contact.name else [_need("about", "name", "Enter your name")]


def _need(section: str, field: str, message: str) -> Need:
    return {"section": section, "field": field, "message": message}


def _key(name: str, keys: Mapping[str, str]) -> list[Need]:
    state = keys[name]
    return [] if state == "set" else [_need("keys", name, _KEY_MESSAGES[name, state])]


def _background(facts: UserFacts) -> list[Need]:
    if facts.schools or facts.employers:
        return []
    return [_need("education", "", "Add a school or a job")]


def _work(facts: UserFacts) -> list[Need]:
    if facts.projects or facts.tools or any(job.bullets for job in facts.employers):
        return []
    return [_need("projects", "", "Add a project, a point about a job, or a tool")]


def _school(facts: UserFacts) -> list[Need]:
    """What the school nearest to complete lacks. One date is enough: many give only the last."""
    if not facts.schools:
        return [_need("education", "", "Add a school")]
    lacking = []
    for n, school in enumerate(facts.schools):
        needs = [] if school.degree else [_need("education", f"{n}.degree", "Enter your degree")]
        if not (school.start or school.end):
            needs.append(_need("education", f"{n}.end", "Enter when you finish, or finished"))
        lacking.append(needs)
    return min(lacking, key=len)


def _points(facts: UserFacts) -> list[Need]:
    if any(entry.bullets for entry in (*facts.employers, *facts.projects)):
        return []
    message = "Add at least one point about what you did"
    if facts.employers:
        return [_need("experience", "0.bullets", message)]
    if facts.projects:
        return [_need("projects", "0.bullets", message)]
    return [_need("experience", "", "Add a job or a project, with at least one point")]
