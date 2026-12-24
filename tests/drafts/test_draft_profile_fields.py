"""The profile's new fields in an email: which may be used, and which the model never sees."""

from __future__ import annotations

import dataclasses

import pytest
from draft_samples import FACTS, GOOD, POSTING, RECRUITER_ROLE, answer, with_extra

from medici.drafts import DraftRejectedError, draft_email
from medici.model import FakeModelClient
from medici.resume.schema.facts import ContactFact

LINK = "https://code.example.test/tidepool"
FULL = dataclasses.replace(
    FACTS,
    schools=(
        dataclasses.replace(
            FACTS.schools[0], awards=("Larkspur Scholarship",), courses=("Compilers",)
        ),
    ),
    projects=(dataclasses.replace(FACTS.projects[0], link=LINK),),
    contact=ContactFact(
        "Wren Talbot-Ashe",
        "wren@example.test",
        "+1 555 0100",
        ("https://people.example.test/wren",),
        "Marrowgate",
    ),
)


def _draft(client, **options):
    return draft_email(POSTING, "Dana Example", RECRUITER_ROLE, FULL, client, **options)


@pytest.mark.privacy
def test_no_private_detail_or_preference_reaches_the_model():
    client = FakeModelClient([answer("too short"), answer()])  # both attempts are checked
    draft = _draft(client, sign_off="Warmly from the workshop,")
    assert len(client.prompts) == 2
    for prompt in client.prompts:
        for private in ("Wren", "Talbot", "555 0100", "Marrowgate", "wren", LINK, "Warmly"):
            assert private not in prompt
        assert "people.example.test" not in prompt and "code.example.test" not in prompt
        assert "Larkspur Scholarship" in prompt
    assert draft.body == f"Hi Dana,\n\n{GOOD}\n\nWarmly from the workshop,\nWren Talbot-Ashe"


def test_an_award_and_a_course_the_user_entered_may_be_named():
    text = with_extra("I also won the Larkspur Scholarship and took Compilers.")
    assert "Larkspur" in _draft(FakeModelClient([answer(text)])).body


def test_an_award_the_user_did_not_enter_is_refused():
    text = with_extra("I also won the Brindlewood Medal.")
    with pytest.raises(DraftRejectedError):
        _draft(FakeModelClient([answer(text), answer(text)]))
