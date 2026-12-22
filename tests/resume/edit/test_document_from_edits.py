"""Edited resume JSON from the browser becomes a ResumeDocument without losing anything."""

from __future__ import annotations

import pytest

from medici.resume.edit import document_from_edits
from medici.resume.prompt.generate import facts_to_resume_document
from tests.resume.sample_fact_sets import SAMPLE_FACT_SETS

_EMPTY = {"education": [], "experience": [], "skills": []}


@pytest.mark.parametrize("facts", SAMPLE_FACT_SETS)
def test_round_trip(facts):
    doc = facts_to_resume_document(facts)
    assert document_from_edits(doc.to_dict()) == doc


def test_half_finished_entries_and_exact_text_are_kept():
    data = {
        "education": [{"school": "North Example Institute", "degree": "", "dates": None}],
        "experience": [{"employer": "", "title": " Engineer ", "dates": "", "bullets": ["", "a "]}],
        "projects": [{"name": "", "tools": [""]}],
        "skills": ["Python", ""],
    }
    doc = document_from_edits(data)
    assert doc.education[0].degree == "" and doc.education[0].dates == ""
    assert doc.experience[0].title == " Engineer "
    assert doc.experience[0].bullets == ("", "a ")
    assert doc.projects[0].tools == ("",)
    assert doc.skills == ("Python", "")


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ([], "the resume must be an object"),
        ({"education": [], "skills": []}, "experience must be a list"),
        ({**_EMPTY, "projects": "x"}, "projects must be a list"),
        ({**_EMPTY, "experience": ["x"]}, "Experience 1 must be an object"),
        ({**_EMPTY, "experience": [{"title": {"a": 1}}]}, "Experience 1, title must be text"),
        # A plain string here would otherwise turn into one bullet per letter.
        ({**_EMPTY, "experience": [{"bullets": "abc"}]}, "Experience 1, bullets must be a list"),
        ({**_EMPTY, "projects": [{"tools": ["a", 5]}]}, "Project 1, tool 2 must be text"),
        ({**_EMPTY, "skills": [None]}, "Skill 1 must be text"),
        # Dropping an unknown field would silently lose what the user typed.
        ({**_EMPTY, "awards": []}, "the resume has a field that is not supported"),
        ({**_EMPTY, "education": [{"gpa": "4"}]}, "Education 1 has a field that is not supported"),
        ({**_EMPTY, "skills": ["x" * 100_001]}, "too long"),
        ({**_EMPTY, "skills": [""] * 2_001}, "too many"),
    ],
)
def test_wrong_shapes_are_refused_with_the_place(data, message):
    with pytest.raises(ValueError, match=message):
        document_from_edits(data)


@pytest.mark.privacy
def test_refusals_do_not_repeat_what_was_typed():
    with pytest.raises(ValueError) as caught:
        document_from_edits({**_EMPTY, "experience": [{"Quillon": "x"}]})
    assert "Quillon" not in str(caught.value)
