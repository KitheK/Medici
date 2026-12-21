"""draft_email: what comes back, what the model is told, and the single retry."""

from __future__ import annotations

import dataclasses

import pytest
from draft_samples import (
    FACTS,
    GOOD,
    POSTING,
    RECRUITER_ROLE,
    SUBJECT,
    TEAM_ROLE,
    answer,
    with_extra,
)

from medici.drafts import NAME_PLACEHOLDER, DraftRejectedError, EmailDraft, draft_email
from medici.model import FakeModelClient, TransportError
from medici.posting.models import Posting
from medici.resume.schema.facts import UserFacts


def _draft(client, *, name="Dana Example", role=RECRUITER_ROLE, posting=POSTING, facts=FACTS):
    return draft_email(posting, name, role, facts, client)


def test_good_answer_becomes_a_complete_draft():
    draft = _draft(FakeModelClient([answer()]))
    assert draft == EmailDraft(
        subject=SUBJECT, body=f"Hi Dana,\n\n{GOOD}\n\nThanks,\n{NAME_PLACEHOLDER}"
    )


def test_missing_user_name_is_a_marked_place_not_an_invented_name():
    assert NAME_PLACEHOLDER == "[Your name]"
    assert _draft(FakeModelClient([answer()])).body.endswith("\n[Your name]")


@pytest.mark.parametrize(
    ("name", "greeting"),
    [
        ("Dana Example", "Hi Dana,"),
        ("  Dana   Example ", "Hi Dana,"),
        ("Dana Example, PhD", "Hi Dana,"),
        ("Example, Dana", "Hi Example, Dana,"),
        ("Dr. Dana Example", "Hi Dr. Dana Example,"),
        ("D. Example", "Hi D. Example,"),
        ("Zoë", "Hi Zoë,"),
    ],
)
def test_greeting(name, greeting):
    assert _draft(FakeModelClient([answer()]), name=name).body.splitlines()[0] == greeting


@pytest.mark.parametrize(
    "name",
    ["", "  ", "Dana\nBcc: x", "dana@example.test", "https://example.test", "Dana <b>", "D" * 101],
)
def test_unusable_name_is_refused_before_the_model_is_called(name):
    client = FakeModelClient([answer()])
    with pytest.raises(ValueError, match="person_name"):
        _draft(client, name=name)
    assert client.prompts == []


def test_posting_without_company_or_title_is_refused():
    client = FakeModelClient([answer()])
    with pytest.raises(ValueError, match="company or title"):
        _draft(client, posting=Posting(None, None, " ", "text", None))
    assert client.prompts == []


def test_empty_facts_are_refused():
    client = FakeModelClient([answer()])
    with pytest.raises(ValueError, match="facts"):
        _draft(client, facts=UserFacts((), (), ()))
    assert client.prompts == []


def test_prompt_leaves_out_details_the_model_does_not_need():
    client = FakeModelClient([answer()])
    _draft(client, name="Dana Zephyrine")
    for private in ("Dana", "Zephyrine", "Mallory", "quillmark.example.test"):
        assert private not in client.prompts[0]


def test_prompt_holds_role_posting_and_facts():
    client = FakeModelClient([answer()])
    _draft(client)
    for needed in ("University Recruiter", "Quillmark", "Loominary Labs", "Tidepool", "Kafka"):
        assert needed in client.prompts[0]


@pytest.mark.parametrize(
    ("role", "recruiter"),
    [
        ("University Recruiter", True),
        ("Technical Recruiter, Engineering", True),
        ("Talent Acquisition Partner", True),
        ("HR Coordinator", True),
        ("Early Careers Lead", True),
        ("Senior Software Engineer, Billing", False),
        ("Software Engineer, Talent Platform", False),
        ("Hiring Manager, Billing", False),
        ("Chris's team lead", False),
        ("", False),
    ],
)
def test_recruiter_and_team_member_get_different_directions(role, recruiter):
    client = FakeModelClient([answer()])
    _draft(client, role=role)
    assert ("The reader works in recruiting" in client.prompts[0]) is recruiter
    assert ("The reader works on a team" in client.prompts[0]) is not recruiter


def test_one_retry_that_says_what_was_wrong():
    client = FakeModelClient([answer(with_extra("I also know Terraform.")), answer()])
    assert _draft(client).subject == SUBJECT
    assert len(client.prompts) == 2
    assert "Terraform" not in client.prompts[0]
    assert "Terraform" in client.prompts[1]


def test_second_bad_answer_is_a_clear_error():
    bad = answer(with_extra("I also know Terraform."))
    client = FakeModelClient([bad, bad, answer()])
    with pytest.raises(DraftRejectedError, match="Terraform") as caught:
        _draft(client)
    assert len(client.prompts) == 2
    assert caught.value.problems


def test_answer_of_the_wrong_shape_is_retried():
    client = FakeModelClient([{"subject": SUBJECT}, answer()])
    assert _draft(client).subject == SUBJECT


def test_extra_fields_such_as_a_recipient_are_not_accepted():
    client = FakeModelClient([{**answer(), "to": "someone@example.test"}, answer()])
    assert {f.name for f in dataclasses.fields(_draft(client))} == {"subject", "body"}
    assert len(client.prompts) == 2


def test_network_failure_is_not_retried():
    class Down:
        calls = 0

        def complete_json(self, prompt, schema):
            self.calls += 1
            raise TransportError("down")

    client = Down()
    with pytest.raises(TransportError):
        _draft(client)
    assert client.calls == 1


def test_team_member_draft_works_end_to_end():
    message = GOOD.replace(
        "Is the team still reading applications for this role?",
        "What does an intern on the Billing team usually work on first?",
    )
    draft = _draft(FakeModelClient([answer(message)]), role=TEAM_ROLE)
    assert "usually work on first?" in draft.body
