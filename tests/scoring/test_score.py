"""Tests for choosing who to show (issue E3-2)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from medici.contacts.models import Contact
from medici.posting.models import Posting
from medici.scoring.score import choose_people

ROOT = Path(__file__).resolve().parents[2]
TEAM_URL = "https://brightloom.example.test/team/"
BLOG_URL = "https://brightloom.example.test/blog/"

INTERN = Posting(
    company="Brightloom Robotics",
    domain="brightloom.example.test",
    title="Software Engineering Intern, Fleet Software",
    team_text="Join the Fleet Software team.",
    named_contact=None,
)


def posting(**changes):
    fields = {name: getattr(INTERN, name) for name in Posting.__slots__}
    return Posting(**{**fields, **changes})


def person(name, role, url=TEAM_URL):
    return Contact(name=name, role_text=role, source_url=url, excerpt=f"{name} {role}")


def nobody(_contact):
    return False


def choose(contacts, *, job=INTERN, is_suppressed=nobody):
    return choose_people(job, contacts, is_suppressed=is_suppressed)


def names(chosen):
    return [c.contact.name for c in chosen]


def fixture_team():
    """The ten people on the fixture team page."""
    html = (ROOT / "fixtures/site/team/index.html").read_text(encoding="utf-8")
    return [person(n, r) for n, r in re.findall(r"<h2>(.+?)</h2><p>([^.<]+)", html)]


def test_page_with_ten_contacts_is_capped_at_one_recruiter_and_two_team():
    contacts = fixture_team()
    assert len(contacts) == 10
    chosen = choose(contacts)
    assert [c.label for c in chosen] == ["recruiter", "team", "team"]
    assert names(chosen) == ["Marisol Quenby", "Tobias Wrenfield", "Ines Calderbrook"]


def test_cap_holds_when_everyone_is_a_recruiter_or_a_perfect_match():
    contacts = [person(f"Recruiter {n}", "Technical Recruiter") for n in "ABCDE"]
    contacts += [person(f"Engineer {n}", "Software Engineer, Fleet Software") for n in "ABCDE"]
    labels = [c.label for c in choose(contacts)]
    assert labels == ["recruiter", "team", "team"]


def test_spare_recruiter_does_not_take_a_team_place():
    recruiters = [person(n, "Recruiter") for n in ("Marisol Quenby", "Saskia Penhallow")]
    chosen = choose(recruiters)
    assert [c.label for c in chosen] == ["recruiter"]


def test_original_contact_with_its_source_is_returned():
    contact = person("Ines Calderbrook", "Software Engineer, Fleet Software")
    assert choose([contact])[0].contact is contact


def test_nobody_to_choose_from():
    assert choose([]) == []


# Suppression


@pytest.mark.privacy
def test_suppressed_person_is_dropped_and_the_next_one_takes_the_place():
    chosen = choose(fixture_team(), is_suppressed=lambda c: c.name == "Tobias Wrenfield")
    assert names(chosen) == ["Marisol Quenby", "Ines Calderbrook", "Emeka Straithe"]


@pytest.mark.privacy
def test_suppressing_one_mention_drops_the_person_from_every_page():
    contacts = [
        person("Ines Calderbrook", "Software Engineer, Fleet Software"),
        person("INES  Calderbrook", "Fleet Software author", BLOG_URL),
    ]
    assert choose(contacts, is_suppressed=lambda c: c.source_url == BLOG_URL) == []


@pytest.mark.privacy
def test_person_named_in_the_posting_is_still_dropped_when_suppressed():
    job = posting(named_contact="Marisol Quenby")
    chosen = choose(
        [person("Marisol Quenby", "Recruiter")], job=job, is_suppressed=lambda _c: True
    )
    assert chosen == []


@pytest.mark.privacy
def test_failed_suppression_check_shows_nobody():
    def broken(_contact):
        raise RuntimeError("store unavailable")

    with pytest.raises(RuntimeError):
        choose(fixture_team(), is_suppressed=broken)


# The same person on two pages


@pytest.mark.parametrize("second", ["Ines Calderbrook", "ines  calderbrook", "Inés Calderbrook"])
def test_person_found_on_two_pages_is_shown_once(second):
    team = person("Ines Calderbrook", "Software Engineer, Fleet Software")
    blog = person(second, "Engineer", BLOG_URL)
    for contacts in ([team, blog], [blog, team]):
        chosen = choose(contacts)
        assert [c.contact for c in chosen] == [team]


def test_person_with_a_recruiter_role_on_one_page_is_not_also_team():
    contacts = [
        person("Marisol Quenby", "Fleet Software Engineer", BLOG_URL),
        person("Marisol Quenby", "Technical Recruiter"),
    ]
    assert [(c.label, c.contact.source_url) for c in choose(contacts)] == [("recruiter", TEAM_URL)]


# Labels


@pytest.mark.parametrize(
    "role",
    ["Technical Recruiter", "Engineering Recruiter", "Head of Talent", "Talent Acquisition Partner",
     "University Recruiting", "HR Manager", "People Operations Lead", "Sourcer"],
)
def test_recruiting_roles_are_labelled_recruiter(role):
    assert [c.label for c in choose([person("Marisol Quenby", role)])] == ["recruiter"]


@pytest.mark.parametrize(
    "role",
    ["Software Engineer, Recruiting Tools", "Engineering Manager, Talent Platform",
     "Software Developer, HR Systems"],
)
def test_people_who_build_recruiting_software_are_team(role):
    assert [c.label for c in choose([person("Dov Harkness", role)])] == ["team"]


# Ranking and confidence


def test_same_team_beats_same_job_elsewhere():
    chosen = choose([
        person("Orrin Dacosta-Finch", "Software Engineer, Payments"),
        person("Emeka Straithe", "Data Engineer, Fleet Software"),
    ])
    assert [(c.contact.name, c.confidence) for c in chosen] == [
        ("Emeka Straithe", "high"),
        ("Orrin Dacosta-Finch", "low"),
    ]


def test_same_team_in_another_job_is_medium():
    assert choose([person("Pilar Oakhaven", "Fleet Operations")])[0].confidence == "medium"


def test_person_the_posting_names_ranks_first():
    job = posting(team_text="Join the Fleet Software team led by Dov Harkness.")
    chosen = choose(fixture_team(), job=job)
    assert names(chosen)[1] == "Dov Harkness"
    assert chosen[1].confidence == "high"


def test_recruiter_the_posting_names_beats_other_recruiters():
    contacts = [person("Saskia Penhallow", "Technical Recruiter"), person("Marisol Quenby", "HR")]
    chosen = choose(contacts, job=posting(named_contact="Marisol Quenby"))
    assert names(chosen) == ["Marisol Quenby"]
    assert chosen[0].confidence == "high"


def test_ordinary_word_in_the_posting_is_not_a_name_match():
    job = posting(team_text="You will join the Fleet Software team.")
    assert choose([person("Will", "Chef")], job=job) == []


@pytest.mark.parametrize(
    ("role", "confidence"),
    [("Technical Recruiter", "high"), ("Head of Talent", "medium"), ("HR Manager", "low")],
)
def test_recruiter_confidence_follows_how_explicit_the_role_is(role, confidence):
    assert choose([person("Marisol Quenby", role)])[0].confidence == confidence


def test_person_with_nothing_in_common_with_the_posting_is_not_shown():
    assert choose([person("Pilar Oakhaven", "Office Chef"), person("Dov Harkness", "")]) == []


def test_seniority_and_company_name_are_not_a_match():
    job = posting(title="Senior Technical Writer", team_text="Work at Brightloom Robotics.")
    assert choose([person("Dov Harkness", "Senior Chef at Brightloom Robotics")], job=job) == []


def test_posting_without_title_or_team_gives_only_a_recruiter():
    chosen = choose(fixture_team(), job=posting(title=None, team_text=None, company=None))
    assert [c.label for c in chosen] == ["recruiter"]


def test_equal_matches_keep_page_order():
    role = "Software Engineer, Fleet Software"
    people = [person(n, role) for n in ("Ines Calderbrook", "Emeka Straithe", "Dov Harkness")]
    assert names(choose(people)) == ["Ines Calderbrook", "Emeka Straithe"]
