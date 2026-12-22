"""User facts schema parsing and allowlists."""

from __future__ import annotations

from medici.resume.schema.facts import (
    EmployerFact,
    SchoolFact,
    UserFacts,
    allowed_dates,
    allowed_employers,
    allowed_schools,
    allowed_tools,
)


def test_allowlists_aggregate_user_facts():
    facts = UserFacts(
        employers=(
            EmployerFact(name="A", start="Jan 2020", end="Dec 2020"),
            EmployerFact(name="B", start="Feb 2021", end="Present"),
        ),
        schools=(SchoolFact(name="C", start="2016", end="2020"),),
        tools=("Python", "Go"),
        projects=(),
    )
    assert allowed_employers(facts) == frozenset({"A", "B"})
    assert allowed_schools(facts) == frozenset({"C"})
    assert allowed_tools(facts) == frozenset({"python", "go"})
    assert "Jan 2020" in allowed_dates(facts)
    assert "Present" in allowed_dates(facts)


def test_user_facts_from_dict_requires_employers_schools_tools():
    data = {
        "employers": [{"name": "Loominary Labs", "title": "Engineer"}],
        "schools": [{"name": "North Example Institute"}],
        "tools": ["Python"],
    }
    facts = UserFacts.from_dict(data)
    assert facts.employers[0].name == "Loominary Labs"
    assert facts.tools == ("Python",)


# --- E5-6: the user's own contact details ---------------------------------------------------

import pytest  # noqa: E402

from medici.resume.schema import UserFacts as _Facts  # noqa: E402

_BASE = {"employers": [], "schools": [], "tools": []}


def test_contact_details_are_read_and_kept_out_of_what_a_model_sees():
    facts = _Facts.from_dict(
        {
            **_BASE,
            "contact": {
                "name": " Wren Talbot-Ashe ",
                "email": "wren@example.test",
                "phone": "+1 (555) 010-0100",
                "links": ["https://example.test/wren", ""],
            },
        }
    )
    assert facts.contact.name == "Wren Talbot-Ashe"
    assert facts.contact.links == ("https://example.test/wren",)
    assert "contact" not in facts.to_dict()  # prompts call to_dict()
    assert facts.to_dict(with_contact=True)["contact"]["email"] == "wren@example.test"
    again = _Facts.from_dict(facts.to_dict(with_contact=True))
    assert again.contact == facts.contact


def test_a_blank_contact_is_no_contact():
    facts = _Facts.from_dict({**_BASE, "contact": {"name": "", "email": "", "links": [""]}})
    assert facts.contact is None


@pytest.mark.parametrize(
    "contact",
    [
        {"email": "wren@example.test"},  # a name is needed once anything is given
        {"name": "Wren", "email": "not an email"},
        {"name": "Wren", "phone": "call me"},
        {"name": "Wren", "links": ["javascript:alert(1)"]},
        {"name": "Wren", "links": ["ftp://example.test"]},
        {
            "name": "Wren",
            "links": ["https://a.test", "https://b.test", "https://c.test", "https://d.test"],
        },
    ],
)
def test_bad_contact_details_are_refused(contact):
    with pytest.raises(ValueError):
        _Facts.from_dict({**_BASE, "contact": contact})
