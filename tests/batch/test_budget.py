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
    budget_for,
    estimate_tokens,
    prices_for,
)
from medici.discovery import SearchAnswer
from medici.model.client import ModelError
from medici.model.fake import FakeModelClient
from medici.model.providers import PROVIDERS
from medici.model.turns import ToolCall, ToolResult, ToolSpec, Turn, UserText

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


# --- text, tool calls and each provider's prices (E17-4) ---------------------------------------

TOOLS = [ToolSpec("open_role", "Open one role.", {"type": "object", "properties": {}})]


class Talker:
    """Answers with text, or with one tool call."""

    def __init__(self, *, fails: bool = False) -> None:
        self.fails, self.calls = fails, 0

    def _answer(self, answer):
        self.calls += 1
        if self.fails:
            raise ModelError("no answer")
        return answer

    def complete_text(self, prompt):  # noqa: ARG002
        return self._answer("x" * 30)

    def next_turn(self, conversation, tools):  # noqa: ARG002
        return self._answer(Turn("abc", (ToolCall("1", "open_role", {}),), {"id": "x" * 300}))


CALLS = {
    "text": lambda client: client.complete_text("p" * 300),
    "turn": lambda client: client.next_turn([UserText("p" * 300)], TOOLS),
}


@pytest.mark.parametrize("ask", CALLS.values(), ids=CALLS)
def test_text_and_tool_calls_are_held_to_the_cap_and_charged(ask):
    inner, budget = Talker(), Budget("1", prices=PRICES)
    assert ask(MeteredClient(inner, budget))
    spent = budget.spent
    assert spent.model_calls == 1 and spent.input_tokens > 100 and spent.output_tokens >= 10
    assert spent.cost == PRICES.model_cost(spent.input_tokens, spent.output_tokens)

    # One request at most, unlike JSON, which may be asked for twice.
    worst = PRICES.model_cost(spent.input_tokens, MODEL_MAX_TOKENS)
    small = Budget(worst - Decimal("0.000001"), prices=PRICES)
    with pytest.raises(BudgetExhausted):
        ask(MeteredClient(inner, small))
    assert inner.calls == 1 and small.spent == Usage()

    failed = Budget(worst, prices=PRICES)
    with pytest.raises(ModelError):
        ask(MeteredClient(Talker(fails=True), failed))
    assert failed.spent.cost == worst


def test_a_longer_conversation_costs_more_with_all_that_goes_back_to_the_service():
    turn = Turn("", (ToolCall("1", "open_role", {}),), {"signature": "s" * 900})
    result = ToolResult("1", "open_role", "r" * 600)
    budget = Budget("1", prices=PRICES)
    client = MeteredClient(Talker(), budget)
    client.next_turn([UserText("p")], TOOLS)
    first = budget.spent.input_tokens
    client.next_turn([UserText("p"), turn, result], TOOLS)
    assert budget.spent.input_tokens - 2 * first >= 500


def test_the_prices_are_those_of_the_provider_in_use(monkeypatch):
    monkeypatch.setenv("MEDICI_MODEL_PROVIDER", "gemini")
    monkeypatch.setenv("MEDICI_SEARCH_PROVIDER", "openai")
    budget = Budget("1")
    MeteredClient(Talker(), budget).complete_text("p" * 300)
    used, gemini = budget.spent, PROVIDERS["gemini"].prices
    assert used.cost == (
        used.input_tokens * gemini.input + used.output_tokens * gemini.output
    ) / Decimal(1_000_000)
    MeteredSearch(Search(), budget).search("find", max_searches=1)
    search, openai = budget.spent - used, prices_for("openai")
    assert search.cost == openai.search_cost(1, search.input_tokens, search.output_tokens)
    assert openai.per_search == Decimal("0.01")


def test_a_change_of_provider_counts_for_the_next_client(monkeypatch):
    budget = Budget("1")
    monkeypatch.setenv("MEDICI_MODEL_PROVIDER", "openai")
    before = MeteredClient(Talker(), budget)
    monkeypatch.setenv("MEDICI_MODEL_PROVIDER", "gemini")
    after = MeteredClient(Talker(), budget)
    before.complete_text("p")
    first = budget.spent
    after.complete_text("p")
    assert budget.spent.cost - first.cost > 2 * first.cost
    before.complete_text("p")
    assert budget.spent.cost == first.cost * 2 + (after._prices.model_cost(
        first.input_tokens, first.output_tokens
    ))  # fmt: skip


def test_a_local_model_costs_nothing_and_every_provider_has_prices(monkeypatch):
    monkeypatch.setenv("MEDICI_MODEL_PROVIDER", "local")
    budget = Budget("0")
    MeteredClient(Talker(), budget).complete_text("p")
    assert budget.spent.cost == 0 and budget.spent.model_calls == 1
    for name in PROVIDERS:
        assert (prices_for(name).output_per_mtok > 0) is (name != "local")
    assert prices_for(None) == Prices()


def test_a_budget_for_two_named_providers_ignores_the_choice(monkeypatch):
    monkeypatch.setenv("MEDICI_MODEL_PROVIDER", "local")
    budget = budget_for("1", writing="gemini", search="openai")
    MeteredClient(Talker(), budget).complete_text("p" * 300)
    used = budget.spent
    assert used.cost == prices_for("gemini").model_cost(used.input_tokens, used.output_tokens) > 0
    MeteredSearch(Search(), budget).search("find", max_searches=1)
    search = budget.spent - used
    assert search.cost == prices_for("openai").search_cost(
        1, search.input_tokens, search.output_tokens
    )
    assert budget_for("1", writing="openai", search=None).limit == 1
    with pytest.raises(ValueError):
        budget_for("1", writing="somebody", search=None)
