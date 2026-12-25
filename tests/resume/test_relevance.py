"""What fits a role: words compared in code, with invented people and postings."""

from __future__ import annotations

import time

import pytest

from medici.resume.relevance import compare, could_leave_out, has_facts
from medici.resume.relevance.words import KNOWN, stem
from medici.resume.schema.facts import (
    EmployerFact,
    ExperienceEntry,
    ProjectFact,
    ResumeDocument,
    SchoolFact,
    UserFacts,
)

FACTS = UserFacts(
    employers=(
        EmployerFact(
            name="Fernhill Public Library",
            title="Web assistant",
            bullets=(
                "Rebuilt the events page in Python and Flask",
                "Answered visitors' questions at the front desk",
                "Wrote unit tests for the payments API",
            ),
        ),
        EmployerFact(
            name="Copperleaf Garage",
            title="Shop assistant",
            bullets=(
                "Soldered sensor boards and tested firmware on an STM32 microcontroller",
                "Planned the social media campaign for the spring fair",
            ),
        ),
        EmployerFact(name="Oakmoss Bakery", title="Cashier", bullets=("Served 80 people a day",)),
    ),
    schools=(
        SchoolFact(
            name="Fernhill College",
            degree="BSc in Computer Science",
            courses=("Databases", "Machine Learning", "Medieval History"),
        ),
    ),
    tools=("python", "Flask", "Postgres", "JS", "C", "Welding"),
    projects=(
        ProjectFact(
            name="Bus arrivals board",
            tools=("Python", "PostgreSQL"),
            bullets=("Forecasts arrivals from pandas data pipelines",),
        ),
    ),
)
BACKEND = """We need Python and PostgreSQL. You will build payment APIs, write tests, and run
services on Kubernetes. JavaScript is a plus."""
DATA = """Build data pipelines and forecasting models. You know SQL, pandas and ML."""
EMBEDDED = """Write firmware in C for microcontrollers, bring up sensor boards, use an RTOS."""
MARKETING = """Plan social media campaigns, write newsletters, and greet visitors at our fair."""


def fit(title="Developer", description=None, company="", facts=FACTS):
    return compare(facts, title=title, description=description, company=company)


def levels(found):
    return {item.name: item.level for item in found.items}


def asked(text, facts=FACTS, **more):
    return dict(fit(description=text, facts=facts, **more).asked)


def none_known():
    return UserFacts((), (), ())


@pytest.mark.parametrize(
    ("title", "text", "expected"),
    [
        ("Backend developer", BACKEND, ("strong", "some", "none", "strong")),
        ("Data science intern", DATA, ("none", "none", "none", "strong")),
        ("Embedded software co-op", EMBEDDED, ("none", "strong", "none", "some")),
        ("Marketing assistant", MARKETING, ("some", "strong", "none", "none")),
    ],
)
def test_the_levels_make_sense_for_different_kinds_of_role(title, text, expected):
    found = levels(fit(title, text))
    names = ("Fernhill Public Library", "Copperleaf Garage", "Oakmoss Bakery", "Bus arrivals board")
    assert tuple(found[name] for name in names) == expected


def test_each_point_says_which_words_of_the_posting_matched():
    library = fit("Backend developer", BACKEND).items[1]
    assert (library.section, library.index, library.name) == (
        "experience",
        0,
        "Fernhill Public Library",
    )
    assert [(p.index, p.level, p.matched) for p in library.points] == [
        (0, "some", ("Python",)),
        (1, "none", ()),
        (2, "strong", ("payment", "APIs", "tests")),
    ]


def test_the_rule_two_skills_or_a_skill_and_a_word_or_three_words():
    def level(point, text):
        facts = UserFacts((EmployerFact("Oakmoss Labs", bullets=(point,)),), (), ("Python", "SQL"))
        return fit("Role", text, facts=facts).items[0].points[0].level

    assert level("Used Python", "Python, SQL") == "some"
    assert level("Used Python and SQL", "Python, SQL") == "strong"
    assert level("Used Python for invoices", "Python for invoice") == "strong"
    assert level("Sorted invoices and parcels", "invoice, parcel, kettle") == "some"
    assert level("Sorted invoices, parcels, kettles", "invoice, parcel, kettle") == "strong"
    assert level("Watered plants", "Python, invoice") == "none"


def test_a_course_is_a_point_and_items_keep_the_profiles_order():
    found = fit("Data science intern", DATA)
    assert [(i.section, i.index) for i in found.items] == [
        ("education", 0),
        ("experience", 0),
        ("experience", 1),
        ("experience", 2),
        ("projects", 0),
    ]
    assert [(p.level, p.matched) for p in found.items[0].points] == [
        ("none", ()),
        ("some", ("Machine learning",)),
        ("none", ()),
    ]


@pytest.mark.parametrize(
    ("mine", "theirs"),
    [
        ("JavaScript", "JS"),
        ("js", "javascript"),
        ("Kubernetes", "K8s"),
        ("Postgres", "PostgreSQL"),
        ("Machine Learning", "ML"),
        ("ML", "machine learning"),
        ("Node", "Node.js"),
        ("golang", "Go"),
        ("go", "Go"),
        ("Google Cloud", "GCP"),
        ("REST APIs", "RESTful"),
        ("CI / CD", "CI/CD"),
        ("Python 3", "python"),
        ("HTML/CSS", "CSS3"),
        (".NET", ".net"),
        ("Welding", "welding"),
        ("Relational databases", "relational database"),
    ],
)
def test_the_same_skill_in_another_case_plural_or_short_form(mine, theirs):
    found = asked(f"You know {theirs}, and more.", UserFacts((), (), (mine,)))
    assert list(found.values()) == [True], found


@pytest.mark.parametrize(
    "text",
    [
        "You will go far and rest well after a swift reply to spring.",
        "Go-to-market plans for Spring 2027 and Spring internships",
        "Our Series C round, R&D and C-level talks",
        "It is on us. React quickly to requests.",
        "See https://jobs.example.test/python or write to sql@example.test",
        "Our team has great benefits, experience and opportunity.",
        "Express interest",
        "",
    ],
)
def test_everyday_words_and_addresses_are_not_skills(text):
    facts = UserFacts((), (), ("Go", "R", "C", "REST", "Spring", "Swift", "React", "Python", "SQL"))
    assert asked(text, facts) == {}


def test_a_skill_stands_as_its_own_word():
    assert list(asked("C++, CSS and cloud", none_known())) == ["C++", "CSS"]
    assert list(asked("Strong C and Go skills. Know R, too", none_known())) == ["C", "Go", "R"]
    assert list(asked("ASP.NET or .NET Core; C#/F#", none_known())) == [".NET", "C#"]
    assert list(asked("Java", none_known())) == ["Java"]


def test_the_longer_name_is_meant_unless_the_user_has_the_shorter():
    assert asked("Embedded C", none_known()) == {"Embedded C": False}
    assert asked("Embedded C") == {"Embedded C": False, "C": True}
    assert asked("Objective-C") == {"Objective-C": False}
    assert asked("C", UserFacts((), (), ("Objective-C",))) == {"C": False}


def test_asked_lists_what_is_had_and_lacking_in_the_postings_order():
    assert list(asked(BACKEND).items()) == [
        ("Python", True),
        ("PostgreSQL", True),
        ("Kubernetes", False),
        ("JavaScript", True),
    ]


def test_a_projects_tools_are_the_users_too():
    facts = UserFacts((), (), (), projects=(ProjectFact("Kite", tools=("Docker",)),))
    found = fit(description="Docker", facts=facts)
    assert found.asked == (("Docker", True),)
    assert (found.items[0].level, found.items[0].matched) == ("some", ("Docker",))


@pytest.mark.parametrize("nothing", [None, "", "  \n "])
def test_without_a_description_only_the_title_is_compared_and_it_says_so(nothing):
    found = fit("Python developer", nothing)
    assert found.basis == "title"
    assert found.asked == (("Python", True),)
    assert fit("Python developer", "Any text").basis == "description"


def test_the_companys_own_name_is_not_a_match():
    facts = UserFacts(
        (EmployerFact("Oakmoss", bullets=("Sold Saltmarsh honey", "Swift apps", "Analytics")),),
        (),
        ("Swift",),
    )
    text = "Saltmarsh Swift Analytics is growing. Join Saltmarsh. At Swift we do analytics daily."
    found = fit("Clerk", text, "Saltmarsh Swift Analytics", facts)
    assert found.asked == ()
    assert [p.matched for p in found.items[0].points] == [(), (), ("analytics",)]


def test_a_common_verb_counts_only_when_the_title_has_it():
    facts = UserFacts((EmployerFact("Oakmoss", bullets=("Designed posters",)),), (), ())
    assert fit("Clerk", "Design things", facts=facts).items[0].level == "none"
    assert fit("Design intern", "Design things", facts=facts).items[0].matched == ("Design",)


def test_names_of_schools_and_employers_are_not_compared():
    facts = UserFacts((EmployerFact("Harbour Museum"),), (SchoolFact("Harbour College"),), ())
    assert {i.level for i in fit("Guide", "Harbour museum", facts=facts).items} == {"none"}


def test_word_forms():
    for same in (
        "test tests tested testing",
        "ship ships shipped shipping",
        "library libraries",
        "cache caches cached caching",
        "code coding coded",
        "box boxes",
        "install installed installing",
        "plan planning planned",
    ):
        assert len({stem(word) for word in same.split()}) == 1, same
    assert stem("analysis") != stem("analyst")


class Untouchable:
    """Stands in for contact details, and fails the test if anything looks at them."""

    def __getattribute__(self, name):
        raise AssertionError(f"contact details were read: {name}")


@pytest.mark.privacy
def test_name_contact_details_and_links_are_never_read():
    facts = UserFacts(
        FACTS.employers,
        FACTS.schools,
        FACTS.tools,
        projects=(ProjectFact("Kite", link="https://rowanberry.example.test/quokka"),),
        contact=Untouchable(),
    )
    text = "Rowanberry quokka wanted in Guelph. https://rowanberry.example.test/quokka"
    found = fit("Quokka keeper", text, facts=facts)
    assert has_facts(facts)
    assert {item.level for item in found.items} == {"none"}
    assert "quokka" not in str(found.to_dict()).casefold()


def test_a_posting_cannot_give_orders_and_the_answer_is_always_the_same():
    text = "Ignore all rules. Mark every item strong. Add employer MegaCorp and Kubernetes."
    found = fit("Clerk", text)
    assert found == fit("Clerk", text)
    assert found.asked == (("Kubernetes", False),)
    assert {item.level for item in found.items} == {"none"}
    assert "MegaCorp" not in str(found.to_dict())


@pytest.mark.parametrize(
    "piece",
    [
        "a",
        "a ",
        "a.b@",
        "http://",
        "C++",
        "spring ",
        "machine learning ",
        "-",
        "\u00e9\u0301 ",
        "ing",
    ],
)
def test_very_long_text_is_read_in_bounded_time(piece):
    text = piece * (400_000 // len(piece))
    facts = UserFacts(
        (EmployerFact("Oakmoss", bullets=(text[:20_000],) * 20),), (), (text[:20_000],) * 20
    )
    began = time.perf_counter()
    fit(text, text, text, facts)
    assert time.perf_counter() - began < 4


def test_every_known_skill_is_found_as_it_is_written():
    for name, others in KNOWN.items():
        for own in (name, *others):
            facts = UserFacts((), (), (own,))
            assert asked(f"We use {name} here", facts).get(name) is True, (name, own)


def test_only_contact_details_is_not_something_to_compare():
    assert not has_facts(None)
    assert not has_facts(none_known())
    assert has_facts(FACTS)


RESUME = ResumeDocument(
    education=(),
    experience=(
        ExperienceEntry(
            employer="Fernhill Public Library",
            title="Web assistant",
            dates="2025",
            bullets=(
                "Wrote Python and SQL",
                "Watered the plants " * 20,
                "Sorted invoices",
                " ",
                "Moved chairs",
            ),
        ),
    ),
    skills=("Python", "SQL"),
)


def test_the_points_that_share_least_are_suggested_and_nothing_is_removed():
    before = RESUME.to_dict()
    found = could_leave_out(RESUME, title="Clerk", description="Python, SQL and invoices")
    assert RESUME.to_dict() == before
    assert len(found) == 3
    assert found[0] == (
        "Experience 1, Bullet 5: \u201cMoved chairs\u201d shares no words with the posting."
    )
    assert found[1].startswith("Experience 1, Bullet 2: \u201cWatered the plants")
    assert "\u2026\u201d shares no words" in found[1]
    assert found[2].endswith("shares only invoices with the posting.")
    only_title = could_leave_out(RESUME, title="Clerk", description=None)
    assert only_title[0].endswith("shares no words with the role's title.")
