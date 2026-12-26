"""What each part of Medici still needs from the user, as in the table in docs/frontend-plan.md."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from medici.model.providers import IN_APP, PROVIDERS
from medici.resume.schema.facts import ContactFact, UserFacts
from medici.settings.choice import DEFAULT, Choice

Need = dict[str, str]

_OPT_OUT_MESSAGES = {
    "not_set": "Create the opt-out key",
    "lost": "The opt-out key is missing. Put the old key back",
}


def ready(
    facts: UserFacts | None, keys: Mapping[str, str], choice: Choice | None = None
) -> list[dict[str, Any]]:
    """`keys` gives the state of each key (set, not_set or lost), and `choice` whose are used.

    A need under `keys` has the name of that key as its field, or `writing` or `search` for the
    choice itself.
    """
    facts = facts or UserFacts((), (), ())
    contact = facts.contact or ContactFact(name="")
    choice = choice or Choice(DEFAULT, DEFAULT)
    writing, searching = _writing(choice, keys), _searching(choice, keys)
    people = [*writing, *(need for need in searching if need not in writing), *_opt_outs(keys)]
    email = [*writing, *_name(contact), *_background(facts), *_work(facts)]
    return [
        {"for": "people", "missing": people},
        {"for": "emails", "missing": email},
        {"for": "resume", "missing": [*writing, *resume_needs(facts)]},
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


def _writing(choice: Choice, keys: Mapping[str, str]) -> list[Need]:
    name = choice.writing
    if name not in PROVIDERS:
        message = "The terminal names a service Medici does not know. Correct it there"
        return [_need("keys", "writing", message)]
    provider = PROVIDERS[name]
    if provider.agreement and name not in choice.agreed:
        return [_need("keys", "writing", f"Accept the note on {provider.label}"), *_key(name, keys)]
    return _key(name, keys)


def _searching(choice: Choice, keys: Mapping[str, str]) -> list[Need]:
    if choice.search is None:  # the company's own site is read, which needs no key
        return []
    if choice.search not in PROVIDERS or PROVIDERS[choice.search].search is None:
        message = "The terminal names a service that cannot search the web. Correct it there"
        return [_need("keys", "search", message)]
    return _key(choice.search, keys)


def _key(name: str, keys: Mapping[str, str]) -> list[Need]:
    if name not in IN_APP or keys.get(name) == "set":  # a local model is set up in the terminal
        return []
    return [_need("keys", name, f"Add your {PROVIDERS[name].label} key")]


def _opt_outs(keys: Mapping[str, str]) -> list[Need]:
    state = keys.get("opt_outs", "not_set")
    return [] if state == "set" else [_need("keys", "opt_outs", _OPT_OUT_MESSAGES[state])]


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
