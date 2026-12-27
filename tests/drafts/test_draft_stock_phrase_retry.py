"""E17-7: one more try when a stock phrase is all that is left to put right."""

from __future__ import annotations

from decimal import Decimal

import pytest
from draft_samples import FACTS, POSTING, RECRUITER_ROLE, SUBJECT, answer, with_extra

from medici.batch.budget import BudgetExhausted, MeteredClient, budget_for
from medici.drafts import DraftRejectedError, draft_email
from medici.model import FakeModelClient

STOCK = answer(with_extra("I wanted to reach out about it."))
FALSE = answer(with_extra("I also know Terraform."))
BOTH = answer(with_extra("I wanted to reach out, and I also know Terraform."))


def _draft(client):
    return draft_email(POSTING, "Dana Example", RECRUITER_ROLE, FACTS, client)


def test_the_prompt_names_the_phrase_as_models_write_it():
    client = FakeModelClient([answer()])
    _draft(client)
    assert '"reach out"' in client.prompts[0] and '"reaching out"' in client.prompts[0]


@pytest.mark.parametrize("phrase", ["reach out", "reaching out", "reached out"])
def test_the_phrase_is_still_refused(phrase):
    said = answer(with_extra(f"I thought about {phrase} to the team."))
    with pytest.raises(DraftRejectedError, match="stock phrase"):
        _draft(FakeModelClient([said] * 3))


@pytest.mark.parametrize("first", [STOCK, FALSE, {"subject": SUBJECT}])
def test_a_stock_phrase_alone_after_two_tries_gets_a_third(first):
    client = FakeModelClient([first, STOCK, answer()])
    assert _draft(client).subject == SUBJECT
    assert len(client.prompts) == 3
    assert "reach out" in client.prompts[2].split("An earlier version was refused", 1)[1]


@pytest.mark.parametrize("second", [FALSE, BOTH, {"subject": SUBJECT}])
def test_any_other_problem_still_stops_after_two(second):
    client = FakeModelClient([STOCK, second, answer()])
    with pytest.raises(DraftRejectedError):
        _draft(client)
    assert len(client.prompts) == 2


@pytest.mark.parametrize("third", [STOCK, FALSE])
def test_there_are_never_more_than_three_calls(third):
    client = FakeModelClient([STOCK, STOCK, third, answer()])
    with pytest.raises(DraftRejectedError):
        _draft(client)
    assert len(client.prompts) == 3


def test_a_model_cannot_pass_another_problem_off_as_a_stock_phrase():
    word = "stock phrase that must not be made"
    client = FakeModelClient([STOCK, answer(with_extra(f"I also know Terraform, {word}.")), STOCK])
    with pytest.raises(DraftRejectedError):
        _draft(client)
    assert len(client.prompts) == 2


def test_the_spending_cap_is_asked_before_the_third_call_too():
    inner = FakeModelClient([STOCK, STOCK, answer()])
    budget = budget_for(Decimal(1), writing="openai", search=None)
    metered = MeteredClient(inner, budget)

    class AlmostSpent:
        def complete_json(self, prompt, schema):
            if len(inner.prompts) == 2:
                budget.limit = budget.spent.cost  # nothing is left for a third
            return metered.complete_json(prompt, schema)

    with pytest.raises(BudgetExhausted):
        _draft(AlmostSpent())
    assert len(inner.prompts) == 2 and budget.spent.model_calls == 2
