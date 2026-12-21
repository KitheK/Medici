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


def choose(contacts, *, job=INTERN, is_suppressed=nobody, search=()):
    return choose_people(job, contacts, is_suppressed=is_suppressed, search_contacts=search)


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


# Wider job titles (E3-6)


@pytest.mark.parametrize(
    "title",
    ["Software Development Intern", "Web Development Co-op", "Developer Intern", "SDE Intern",
     "Programming Student"],
)
@pytest.mark.parametrize("role", ["Senior Engineer", "Backend Developer", "Development Manager"])
def test_development_and_engineering_titles_match(title, role):
    job = posting(title=title, team_text=None)
    assert [c.label for c in choose([person("Dov Harkness", role)], job=job)] == ["team"]


@pytest.mark.parametrize(
    "title",
    ["Business Development Intern", "Sales & Business Development Co-op",
     "Learning and Development Intern", "Corporate Development Analyst"],
)
def test_other_kinds_of_development_do_not_match_engineers(title):
    job = posting(title=title, team_text=None)
    people = [person("Dov Harkness", "Senior Engineer"), person("Ines Calderbrook", "CTO")]
    assert choose(people, job=job) == []


def test_co_op_and_term_words_are_not_a_match():
    job = posting(title="Marketing Co-op, Summer 2027 (Remote)", team_text=None)
    people = [person("Dov Harkness", "Co-Founder"), person("Ines Calderbrook", "Summer Camp 2027")]
    assert choose(people, job=job) == []


# The technology lead (E3-6)

DEVELOPMENT = posting(title="Software Development Intern", team_text=None)


@pytest.mark.parametrize(
    "role",
    ["CTO", "Co-Founder & CTO", "Chief Technology Officer", "VP Engineering",
     "VP of Software Engineering", "Vice President, Technology", "Head of Software",
     "Director of Engineering", "Engineering Director"],
)
def test_technology_lead_counts_for_an_engineering_posting(role):
    chosen = choose([person("Dov Harkness", role)], job=DEVELOPMENT)
    assert [(c.label, c.confidence) for c in chosen] == [("team", "low")]


@pytest.mark.parametrize("role", ["Executive Assistant to the CTO", "Former CTO", "CFO"])
def test_people_near_the_technology_lead_do_not_count(role):
    assert choose([person("Dov Harkness", role)], job=DEVELOPMENT) == []


@pytest.mark.parametrize("title", ["Marketing Intern", "Software Sales Intern", None])
def test_technology_lead_does_not_count_for_other_postings(title):
    job = posting(title=title, team_text=None)
    assert choose([person("Dov Harkness", "CTO")], job=job) == []


def test_technology_lead_ranks_below_a_team_match_and_above_a_shared_job_title():
    people = [
        person("Orrin Dacosta-Finch", "Software Engineer, Payments"),
        person("Dov Harkness", "CTO"),
        person("Emeka Straithe", "Fleet Operations"),
    ]
    assert names(choose(people)) == ["Emeka Straithe", "Dov Harkness"]


@pytest.mark.parametrize(
    "team_text",
    ["Fleet team led by Tobias Wrenfield.", "You will report to Linnea Voss-Tarrant."],
)
def test_technology_lead_does_not_count_when_the_posting_names_a_manager(team_text):
    assert choose([person("Dov Harkness", "CTO")], job=posting(team_text=team_text)) == []


def test_a_manager_job_title_is_not_a_named_manager():
    job = posting(team_text="You will report to the Engineering Manager.")
    assert names(choose([person("Dov Harkness", "CTO")], job=job)) == ["Dov Harkness"]


# People found by web search (E3-6)

SEARCH_URL = "https://news.example.test/brightloom"


@pytest.mark.privacy
@pytest.mark.parametrize("role", ["Technical Recruiter", "Software Engineer, Fleet Software"])
def test_person_found_only_by_search_is_never_high_confidence(role):
    found = person("Ines Calderbrook", role, SEARCH_URL)
    job = posting(named_contact="Ines Calderbrook")
    assert choose([found], job=job)[0].confidence == "high"
    assert [(c.contact, c.confidence) for c in choose([], job=job, search=[found])] == [
        (found, "medium")
    ]


def test_search_does_not_raise_low_confidence():
    found = person("Marisol Quenby", "HR Manager", SEARCH_URL)
    assert choose([], search=[found])[0].confidence == "low"


def test_company_page_is_used_for_a_person_found_both_ways():
    on_site = person("Marisol Quenby", "HR Manager")
    found = person("Marisol  QUENBY", "Technical Recruiter", SEARCH_URL)
    chosen = choose([on_site], search=[found])
    assert [(c.contact, c.confidence) for c in chosen] == [(on_site, "low")]


def test_company_page_beats_search_at_the_same_confidence():
    found = person("Pilar Oakhaven", "Technical Recruiter", SEARCH_URL)
    on_site = person("Saskia Penhallow", "Head of Talent")
    assert names(choose([on_site], search=[found])) == ["Saskia Penhallow"]


def test_cap_covers_both_sources_together():
    role = "Software Engineer, Fleet Software"
    found = [person(f"Engineer {n}", role, SEARCH_URL) for n in "ABC"]
    chosen = choose(fixture_team(), search=found)
    assert [c.label for c in chosen] == ["recruiter", "team", "team"]


@pytest.mark.privacy
@pytest.mark.parametrize("suppressed_url", [TEAM_URL, SEARCH_URL])
def test_suppressing_either_source_drops_the_person_from_both(suppressed_url):
    on_site = person("Marisol Quenby", "Recruiter")
    found = person("Marisol Quenby", "Recruiter", SEARCH_URL)
    chosen = choose(
        [on_site], search=[found], is_suppressed=lambda c: c.source_url == suppressed_url
    )
    assert chosen == []


def test_search_contacts_are_optional():
    chosen = choose_people(
        INTERN, [person("Marisol Quenby", "Recruiter")], is_suppressed=nobody
    )
    assert chosen[0].confidence == "high"
