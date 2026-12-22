"""Anything the user adds that is not in their saved facts gets a warning naming it."""

from __future__ import annotations

from dataclasses import replace

import pytest

from medici.resume.edit import check_edits
from medici.resume.prompt.generate import facts_to_resume_document
from medici.resume.schema.facts import (
    EducationEntry,
    EmployerFact,
    ExperienceEntry,
    ProjectEntry,
    ProjectFact,
    ResumeDocument,
    SchoolFact,
    UserFacts,
)
from medici.resume.schema.validate import ValidationError, validate_resume
from tests.resume.sample_fact_sets import SAMPLE_FACT_SETS

_FACTS = UserFacts(
    employers=(
        EmployerFact(
            name="Loominary Labs",
            title="Platform Engineer",
            location="Ficton, EX",
            start="Jun 2019",
            end="May 2021",
            bullets=("Cut a nightly batch from 4 hours to 20 minutes with Python.",),
        ),
    ),
    schools=(
        SchoolFact(name="North Example Institute", degree="B.S. CS", start="2015", end="2019"),
    ),
    tools=("Python", "PostgreSQL", "Google Cloud"),
    projects=(ProjectFact(name="fixture-cache", start="2018", tools=("Redis",)),),
)
_DOC = facts_to_resume_document(_FACTS)
_MISSING = "is not in your saved facts."


def _job(**changes) -> ResumeDocument:
    return replace(_DOC, experience=(replace(_DOC.experience[0], **changes),))


def _bullet(text: str) -> list[str]:
    return check_edits(_job(bullets=(text,)), _FACTS)


@pytest.mark.parametrize("facts", (*SAMPLE_FACT_SETS, _FACTS))
def test_unedited_facts_give_no_warnings(facts):
    assert check_edits(facts_to_resume_document(facts), facts) == []


@pytest.mark.parametrize(
    ("doc", "warning"),
    [
        (_job(title="Chief Engineer"), f'Experience 1, title: "Chief Engineer" {_MISSING}'),
        (_job(location="Elsewhere"), f'Experience 1, location: "Elsewhere" {_MISSING}'),
        (_job(dates="Jun 2018 -- May 2021"), f'Experience 1, dates: "Jun 2018" {_MISSING}'),
        (replace(_DOC, skills=("Python", "COBOL")), f'Skill 2: "COBOL" {_MISSING}'),
        (
            replace(_DOC, education=(replace(_DOC.education[0], degree="Ph.D."),)),
            f'Education 1, degree: "Ph.D." {_MISSING}',
        ),
        (
            replace(_DOC, projects=(replace(_DOC.projects[0], tools=("Redis", "Kafka")),)),
            f'Project 1, tool 2: "Kafka" {_MISSING}',
        ),
        (
            replace(_DOC, projects=(ProjectEntry(name="moonshot", dates=""),)),
            f'Project 1, name: "moonshot" {_MISSING}',
        ),
    ],
)
def test_each_changed_field_is_named_with_its_place(doc, warning):
    assert check_edits(doc, _FACTS) == [warning]


def test_an_invented_employer_is_flagged_with_everything_claimed_about_it():
    extra = ExperienceEntry(
        employer="Widgetry Co", title="CTO", dates="2001", bullets=("Ran Kubernetes.",)
    )
    warnings = check_edits(replace(_DOC, experience=(*_DOC.experience, extra)), _FACTS)
    assert warnings == [
        f'Experience 2, employer: "Widgetry Co" {_MISSING}',
        f'Experience 2, title: "CTO" {_MISSING}',
        f'Experience 2, dates: "2001" {_MISSING}',
        f'Experience 2, bullet 1: "Kubernetes" {_MISSING}',
    ]


def test_dates_that_exist_but_are_used_wrongly():
    message = 'Experience 1, dates: "May 2021 -- May 2021" does not match your saved dates.'
    assert check_edits(_job(dates="May 2021 -- May 2021"), _FACTS) == [message]


def test_two_jobs_at_the_same_employer_are_both_recognised():
    second = replace(_FACTS.employers[0], title="Intern", start="2017", end="2018", bullets=())
    facts = replace(_FACTS, employers=(*_FACTS.employers, second))
    assert check_edits(facts_to_resume_document(facts), facts) == []


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("Cut a nightly batch from 4 hours to 5 minutes with Python.", ["5"]),
        ("Saved $2M a year", ["$2M"]),
        ("Made the batch 20% faster", ["20%"]),
        ("Moved the batch to Kubernetes", ["Kubernetes"]),
        ("Moved the batch to kubernetes", ["kubernetes"]),
        ("Kubernetes migration", ["Kubernetes"]),
        ("Built it with MongoDB and C++", ["MongoDB", "C++"]),
        ("Rewrote Python/Scala jobs", ["Scala"]),
        ("Won the Ficton Prize, then the Ficton Prize again", ["Prize"]),
    ],
)
def test_details_added_to_a_bullet_are_named(text, named):
    assert _bullet(text) == [f'Experience 1, bullet 1: "{item}" {_MISSING}' for item in named]


@pytest.mark.parametrize(
    "text",
    [
        "Reworked the nightly batch in production with two colleagues.",
        "Led the move of Loominary's batch to Google Cloud. Trained the team.",
        "cut a nightly batch  from 4 hours to 20 minutes with python.",
        "I used PostgreSQL in Jun 2019",
        "",
    ],
)
def test_rewording_without_new_details_is_quiet(text):
    assert _bullet(text) == []


def test_an_entry_without_a_name_is_mentioned_but_a_blank_one_is_not():
    blank = ExperienceEntry(employer=" ", title="", dates="")
    unnamed = EducationEntry(school="", degree="B.S. CS", dates="")
    doc = replace(_DOC, experience=(blank,), education=(unnamed,))
    assert check_edits(doc, _FACTS)[0] == "Education 1, school: this is empty."
    assert not [w for w in check_edits(doc, _FACTS) if w.startswith("Experience")]


def test_characters_the_pdf_cannot_print_are_named():
    assert _bullet("Kept latency ≥ target 🚀 café — “ok”") == [
        'Experience 1, bullet 1: "≥" cannot be printed in the PDF.',
        'Experience 1, bullet 1: "🚀" cannot be printed in the PDF.',
    ]


def test_long_text_is_shortened_in_the_warning():
    (warning,) = check_edits(_job(title="x" * 500), _FACTS)
    assert len(warning) < 150


def test_very_long_blank_runs_are_quick():
    assert check_edits(_job(dates=" " * 90_000 + "Jun 2019"), _FACTS) == []


def test_the_strict_validator_still_refuses_what_an_edit_only_warns_about():
    edited = _job(title="Chief Engineer")
    assert check_edits(edited, _FACTS)
    with pytest.raises(ValidationError):
        validate_resume(edited, _FACTS)
