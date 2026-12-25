"""What the owner's live test of 2026-12-25 showed: 29 people proposed, none suggested."""

from __future__ import annotations

import pytest
from larkspur import POSTING, FakeSearchClient, answer

from medici.discovery import doubted, find_people, suggestable
from medici.scoring.score import choose_people

URL = "https://profiles.example.test/in/mara-quill"
QUOTE = (URL, "Profiles", "Mara Quill, Recruiter at Larkspur Imaging")


def line(status="CURRENT", role="Recruiter", name="Mara Quill"):
    return f"PERSON | {name} | {role} | {status}"


# The model says it is not sure they still work there


def test_someone_is_still_suggested_when_only_the_model_is_unsure():
    found = find_people(POSTING, FakeSearchClient(answer(line("UNSURE"), QUOTE)))
    assert [c.name for c in suggestable(found)] == ["Mara Quill"]
    assert doubted(found) == suggestable(found)
    assert found[0].left_signal == "none"  # no source gave a sign


def test_a_sure_person_is_not_doubted():
    found = find_people(POSTING, FakeSearchClient(answer(line(), QUOTE)))
    assert suggestable(found) and doubted(found) == []


@pytest.mark.parametrize("status", ["LEFT", "Left", "LEFT (2024)", "UNKNOWN", "RETIRED", ""])
def test_only_current_and_unsure_people_are_suggested(status):
    found = find_people(POSTING, FakeSearchClient(answer(line(status), QUOTE)))
    assert suggestable(found) == doubted(found) == []


@pytest.mark.parametrize("status", ["current", "CURRENT.", "CURRENT (2026)"])
def test_current_may_be_written_in_other_ways(status):
    found = find_people(POSTING, FakeSearchClient(answer(line(status), QUOTE)))
    assert suggestable(found) and doubted(found) == []


def test_a_sign_in_the_source_still_rules_them_out_when_the_model_is_unsure():
    gone = (URL, "Profiles", "Mara Quill, former Recruiter at Larkspur Imaging")
    found = find_people(POSTING, FakeSearchClient(answer(line("UNSURE"), gone)))
    assert suggestable(found) == doubted(found) == []


def test_a_doubted_person_is_shown_with_low_confidence_and_after_a_sure_one():
    text = f"{line('UNSURE')}\n{line(name='Oren Tansley')}"
    other = (URL, "Profiles", "Oren Tansley, Recruiter at Larkspur Imaging")
    found = find_people(POSTING, FakeSearchClient(answer(text, QUOTE, other)))

    def chosen(people):
        picked = choose_people(
            POSTING,
            [],
            is_suppressed=lambda _: False,
            search_contacts=people,
            doubted=doubted(found),
        )
        return [(p.contact.name, p.confidence) for p in picked]

    assert chosen(suggestable(found)) == [("Oren Tansley", "medium")]
    assert chosen(doubted(found)) == [("Mara Quill", "low")]


def test_the_model_is_told_what_unsure_means():
    client = FakeSearchClient(answer("NOBODY"))
    find_people(POSTING, client)
    assert "UNSURE only when" in client.calls[0][0]
