"""What the model is asked, and reading its answer in the forms it may use."""

from __future__ import annotations

import logging
import time

import pytest
from larkspur import POSTING, FakeSearchClient, answer

from medici.discovery import doubted, find_people, suggestable

QUOTE = (
    "https://profiles.example.test/in/mara-quill",
    "Profiles",
    "Mara Quill, Recruiter at Larkspur Imaging",
)


def found(text, *sources):
    return find_people(POSTING, FakeSearchClient(answer(text, *sources)))


def prompt():
    client = FakeSearchClient(answer("NOBODY"))
    find_people(POSTING, client)
    return " ".join(client.calls[0][0].split())


def test_the_model_is_told_how_to_search():
    asked = prompt()
    assert "up to 3 searches" in asked
    for words in ('"recruiter"', '"talent acquisition"', "contact directory", "profile"):
        assert words in asked


def test_the_model_is_told_what_is_kept_as_proof():
    asked = prompt()
    assert "150 characters" in asked
    assert "title or the quoted passage must show the person's full name" in asked


@pytest.mark.parametrize(
    "line",
    [
        "PERSON | Mara Quill | Recruiter | CURRENT",
        "1. PERSON | Mara Quill | Recruiter | CURRENT",
        "2) **PERSON** | Mara Quill | Recruiter | CURRENT",
        "| PERSON | Mara Quill | Recruiter | CURRENT |",
        "`PERSON | Mara Quill | Recruiter | CURRENT`",
        "PERSON | **Mara Quill** | *Recruiter* | **CURRENT**",
    ],
)
def test_forms_the_model_may_write_the_line_in(line):
    people = found(line, QUOTE)
    assert [c.name for c in suggestable(people)] == ["Mara Quill"]
    assert people[0].contact.role_text == "Recruiter" and doubted(people) == []


@pytest.mark.parametrize(
    "line", ["A PERSON | Mara Quill | Recruiter | CURRENT", "PERSON Mara Quill, Recruiter"]
)
def test_other_text_is_not_a_line(line):
    assert found(line, QUOTE) == []


def test_a_long_odd_answer_is_read_quickly():
    started = time.monotonic()
    found(" \n" * 40_000 + " *" * 40_000 + "\n1. " * 20_000 + "PERSON" + " " * 40_000, QUOTE)
    assert time.monotonic() - started < 5


@pytest.mark.parametrize("status", ["current", "CURRENT (2026)"])
def test_current_may_be_written_loosely(status):
    people = found(f"PERSON | Mara Quill | Recruiter | {status}", QUOTE)
    assert suggestable(people) and doubted(people) == []


@pytest.mark.parametrize("status", ["UNKNOWN", "FORMER", "RETIRED", "NOT CURRENT", ""])
def test_any_other_status_is_not_taken_for_unsure(status):
    assert suggestable(found(f"PERSON | Mara Quill | Recruiter | {status}", QUOTE)) == []


@pytest.mark.privacy
@pytest.mark.parametrize(
    ("text", "unreadable"),
    [
        ("NOBODY", 0),
        ("I found **NOBODY**.", 0),
        ("Mara Quill is a Recruiter at Larkspur Imaging.", 1),
        ("PERSON | Mara Quill | Recruiter", 1),
        ("PERSON | Mara Quill | Recruiter | CURRENT", 0),
    ],
)
def test_the_log_tells_an_unreadable_answer_from_nobody(caplog, text, unreadable):
    with caplog.at_level(logging.INFO, logger="medici.discovery.people"):
        found(text, QUOTE)
    (record,) = [r for r in caplog.records if r.name == "medici.discovery.people"]
    assert record.getMessage().endswith(f" unreadable_answer={unreadable}")
    assert "Quill" not in record.getMessage()
