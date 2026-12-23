"""E9-1: the budget cap on model and search use is enforced in code, before each call."""

from __future__ import annotations

from decimal import Decimal

import pytest

from medici.batch.budget import (
    MODEL_ATTEMPTS,
    MODEL_MAX_TOKENS,
    Budget,
    BudgetExhausted,
    MeteredClient,
    MeteredSearch,
    Prices,
    Usage,
    estimate_tokens,
)
from medici.discovery import SearchAnswer
from medici.model.client import ModelError
from medici.model.fake import FakeModelClient

SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}}
# Round prices make the sums easy to check by hand.
PRICES = Prices(
    input_per_mtok=Decimal("1"),
    output_per_mtok=Decimal("10"),
    per_search=Decimal("0.01"),
    search_input_tokens=1000,
)


class Search:
    def __init__(self, searches: int = 1, *, fails: bool = False) -> None:
        self.searches = searches
        self.fails = fails
        self.calls = 0

    def search(self, prompt: str, *, max_searches: int) -> SearchAnswer:  # noqa: ARG002
        self.calls += 1
        if self.fails:
            raise ModelError("web search failed: unavailable")
        return SearchAnswer(text="abc", citations=(), searches=self.searches)


def test_the_default_prices_are_haiku_and_web_search_list_prices():
    prices = Prices()
    assert prices.input_per_mtok == Decimal("0.10")
    assert prices.output_per_mtok == Decimal("0.50")
    assert prices.per_search == Decimal("0.01")  # $10 per 1,000 searches


def test_tokens_are_estimated_from_characters_and_round_up():
    assert estimate_tokens("") == 0
    assert estimate_tokens("abc") == 1
    assert estimate_tokens("abcd") == 2


def test_a_limit_must_be_a_positive_amount():
    with pytest.raises(ValueError):
        Budget(Decimal("-1"))
    with pytest.raises(ValueError):
        Budget(0.5)  # a float is not an exact amount of money
    assert Budget("0.50").limit == Decimal("0.50")
    assert Budget(2).remaining == Decimal("2")


def test_a_model_call_is_charged_its_estimated_tokens():
    budget = Budget("1", prices=PRICES)
    client = MeteredClient(FakeModelClient([{"ok": True}]), budget)
    assert client.complete_json("x" * 300, SCHEMA) == {"ok": True}

    spent = budget.spent
    assert spent.model_calls == 1
    assert spent.input_tokens > 100  # the prompt, plus the system prompt and schema
    assert spent.output_tokens == estimate_tokens('{"ok": true}')
    assert spent.cost == PRICES.model_cost(spent.input_tokens, spent.output_tokens)
    assert budget.remaining == Decimal("1") - spent.cost


def test_a_model_call_that_might_not_fit_is_refused_before_it_is_made():
    inner = FakeModelClient([{"ok": True}])
    worst = PRICES.model_cost(MODEL_ATTEMPTS * 200, MODEL_ATTEMPTS * MODEL_MAX_TOKENS)
    budget = Budget(worst / 2, prices=PRICES)
    with pytest.raises(BudgetExhausted):
        MeteredClient(inner, budget).complete_json("x" * 300, SCHEMA)
    assert inner.prompts == []  # never sent
    assert budget.spent == Usage()


def test_the_budget_is_not_a_model_error_so_nothing_mistakes_it_for_a_bad_answer():
    assert not issubclass(BudgetExhausted, ModelError)


def test_a_failed_model_call_is_charged_its_worst_case():
    budget = Budget("1", prices=PRICES)
    client = MeteredClient(FakeModelClient([]), budget)  # no answers queued: it raises
    with pytest.raises(ModelError):
        client.complete_json("hello", SCHEMA)
    assert budget.spent.model_calls == 1
    assert budget.spent.output_tokens == MODEL_ATTEMPTS * MODEL_MAX_TOKENS


def test_searches_are_charged_per_search_run_plus_their_result_tokens():
    budget = Budget("1", prices=PRICES)
    answer = MeteredSearch(Search(searches=2), budget).search("find", max_searches=3)
    assert answer.text == "abc"
    spent = budget.spent
    assert spent.searches == 2
    assert spent.model_calls == 0
    assert spent.input_tokens >= 2 * PRICES.search_input_tokens
    assert spent.cost == 2 * PRICES.per_search + PRICES.model_cost(
        spent.input_tokens, spent.output_tokens
    )


def test_a_search_that_might_not_fit_is_refused_before_it_is_made():
    inner = Search()
    budget = Budget("0.02", prices=PRICES)  # three searches cost at least 0.03
    with pytest.raises(BudgetExhausted):
        MeteredSearch(inner, budget).search("find", max_searches=3)
    assert inner.calls == 0
    assert budget.spent == Usage()


def test_a_failed_search_is_charged_its_worst_case():
    budget = Budget("1", prices=PRICES)
    with pytest.raises(ModelError):
        MeteredSearch(Search(fails=True), budget).search("find", max_searches=2)
    assert budget.spent.searches == 2


def test_the_estimated_spend_never_passes_the_cap():
    budget = Budget("0.12", prices=PRICES)
    client = MeteredClient(FakeModelClient([{"ok": True}] * 1000), budget)
    calls = 0
    with pytest.raises(BudgetExhausted):
        while True:
            client.complete_json("x" * 300, SCHEMA)
            calls += 1
    assert calls > 0
    assert budget.spent.cost <= budget.limit
    assert budget.spent.model_calls == calls


def test_a_budget_can_start_from_what_was_already_spent():
    """So one budget can be kept per person and carried from batch to batch."""
    earlier = Usage(model_calls=3, cost=Decimal("0.40"))
    budget = Budget("0.58", prices=PRICES, spent=earlier)
    assert budget.remaining == Decimal("0.18")  # room for one search at most, not three
    with pytest.raises(BudgetExhausted):
        MeteredSearch(Search(), budget).search("find", max_searches=3)
    MeteredSearch(Search(), budget).search("find", max_searches=1)
    assert budget.spent.model_calls == 3 and budget.spent.searches == 1


def test_usage_adds_and_subtracts():
    a = Usage(model_calls=1, searches=2, input_tokens=3, output_tokens=4, cost=Decimal("0.5"))
    b = Usage(model_calls=1, searches=0, input_tokens=1, output_tokens=1, cost=Decimal("0.25"))
    assert a + b == Usage(2, 2, 4, 5, Decimal("0.75"))
    assert (a + b) - b == a
