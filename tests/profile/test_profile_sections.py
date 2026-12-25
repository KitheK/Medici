"""What each section refuses, and where it says the problem is."""

from __future__ import annotations

import pytest

from medici.profile.sections import SectionRefused, with_section
from tests.profile.profile_samples import section


def refused(name, value):
    with pytest.raises(SectionRefused) as caught:
        with_section(name, value, None, {})
    return caught.value.fields


def edited(name, /, **changes):
    value = section(name)
    (value if isinstance(value, dict) else value[0]).update(changes)
    return value


@pytest.mark.parametrize(
    ("name", "changes", "path"),
    [
        ("about", {"email": "nope"}, "about.email"),
        ("about", {"phone": "call me"}, "about.phone"),
        ("about", {"name": " "}, "about.name"),
        ("about", {"city": 5}, "about.city"),
        ("about", {"links": ["javascript:alert(1)"]}, "about.links"),
        ("about", {"links": [f"https://{n}.example.test" for n in range(4)]}, "about.links"),
        ("about", {"links": "https://example.test"}, "about.links"),
        ("education", {"name": " "}, "education.0.name"),
        ("education", {"expected": "yes"}, "education.0.expected"),
        ("education", {"awards": "Medal"}, "education.0.awards"),
        ("education", {"courses": [None]}, "education.0.courses"),
        ("education", {"degree": "half a character \ud800"}, "education.0.degree"),
        ("experience", {"kind": "boss"}, "experience.0.kind"),
        ("experience", {"kind": ["job"]}, "experience.0.kind"),
        ("experience", {"end": "Aug 2026"}, "experience.0.end"),  # current is true
        ("projects", {"link": "ftp://example.test"}, "projects.0.link"),
        ("projects", {"link": "https://[bad"}, "projects.0.link"),
        ("projects", {"tools": ["x"] * 101}, "projects.0.tools"),
        ("skills", {"languages": ["x" * 20_001]}, "skills.languages"),
        ("preferences", {"remote": ""}, "preferences.remote"),
        ("preferences", {"theme": ""}, "preferences.theme"),
        ("preferences", {"sign_off": "Best,\nSomeone"}, "preferences.sign_off"),
    ],
)
def test_the_path_of_a_problem_is_named(name, changes, path):
    assert set(refused(name, edited(name, **changes))) == {path}


def test_every_problem_is_named_at_once():
    fields = refused("about", edited("about", name="", email="x", phone="x"))
    assert set(fields) == {"about.name", "about.email", "about.phone"}


@pytest.mark.parametrize("name", ["about", "education", "experience", "projects", "skills"])
def test_a_field_that_was_not_sent_is_refused_not_erased(name):
    value = section(name)
    entry, path = (value, name) if isinstance(value, dict) else (value[0], f"{name}.0")
    key = list(entry)[-1]
    del entry[key]
    assert set(refused(name, value)) == {f"{path}.{key}"}


@pytest.mark.parametrize("name", ["about", "education", "skills", "preferences"])
def test_wrong_shapes_and_unknown_fields_are_refused(name):
    for value in (None, "text", 5):
        assert set(refused(name, value)) == {name}
    path = f"{name}.0" if isinstance(section(name), list) else name
    assert set(refused(name, edited(name, gender="x"))) == {path}


@pytest.mark.privacy
def test_a_refusal_never_repeats_what_was_typed():
    fields = refused("about", edited("about", email="Quillon at home", phone="Quillon"))
    assert "Quillon" not in str(fields)
    with pytest.raises(SectionRefused) as caught:
        with_section("about", edited("about", email="Quillon at home"), None, {})
    assert "Quillon" not in str(caught.value)


def test_text_is_trimmed_blank_lines_go_and_a_tool_has_one_group():
    facts, _ = with_section(
        "skills",
        edited("skills", languages=[" Go ", "", "Go"], frameworks=[], tools=["Go"], other=[]),
        None,
        {},
    )
    assert facts.tools == ("Go",)
    assert facts.tool_groups.languages == ("Go",)
    assert facts.tool_groups.tools == ()


def test_a_city_alone_needs_no_name():
    blank = {"name": "", "email": "", "phone": "", "links": []}
    facts, _ = with_section("about", {**blank, "city": "Marrowgate"}, None, {})
    assert (facts.contact.name, facts.contact.city) == ("", "Marrowgate")
    facts, _ = with_section("about", {**blank, "city": ""}, None, {})
    assert facts.contact is None

def test_a_new_link_in_about_you_must_be_https():
    fields = refused("about", edited("about", links=["http://example.test/wren"]))
    assert fields == {"about.links": "Each link must start with https://"}


def test_a_new_project_link_must_be_https():
    fields = refused("projects", edited("projects", link="http://example.test/tide"))
    assert fields == {"projects.0.link": "Each link must start with https://"}
