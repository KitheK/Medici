"""A money cap on model and web search use, enforced before each call.

Every call is checked, before it is made, against an estimate of what it could cost at most, and
refused if that would pass the cap. After the call it is charged an estimate of what it cost. A
call that fails is charged its estimated worst case: it may have been billed.

The cap holds against these estimates, not against the bill. The model and search clients do not
report the tokens they use, so tokens are estimated from characters, at the list prices of the
provider in use (its default model); writing and searching can be two of them. Some billed tokens
are not seen at all: thinking, a first attempt the client retried, and search results resent when a
search pauses and continues. Text that packs more tokens per character (CJK, for one) is
underestimated, and prices are those for prompts up to 100,000 tokens. Until the clients report
real usage (``src/medici/model``), set the cap with room to spare.

A ``Budget`` belongs to whoever pays. It is a plain object: keep one per person and start it from
what that person has already spent (``spent=``) to cap their use over a month.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, fields
from decimal import Decimal
from typing import Any, TypeVar

from medici.discovery.search import SearchAnswer, SearchClient
from medici.model import ModelClient
from medici.model.client import SYSTEM_PROMPT, TEXT_SYSTEM_PROMPT
from medici.model.providers import PROVIDERS
from medici.model.turns import Entry, ToolResult, ToolSpec, Turn, UserText
from medici.settings import choice

T = TypeVar("T")

# The clients ask for at most this many output tokens per request (thinking included).
MODEL_MAX_TOKENS = 4096
# A client may send a request twice when the answer is not valid JSON.
MODEL_ATTEMPTS = 2
# The web search client allows this many output tokens per response.
SEARCH_MAX_TOKENS = 16_000
# Newer tokenizers count about one token for every three characters of English, or fewer.
CHARS_PER_TOKEN = 3
# The web search client's system prompt and tool definition, sent with every search.
SEARCH_OVERHEAD_TOKENS = 200
_MILLION = Decimal(1_000_000)


def estimate_tokens(text: str) -> int:
    """Tokens ``text`` is likely to take, rounded up. High for English, low for CJK text."""
    return math.ceil(len(text) / CHARS_PER_TOKEN)


@dataclass(frozen=True, slots=True)
class Prices:
    """List prices in US dollars. The defaults are Claude Haiku 5.5 for prompts up to 100,000
    tokens and the web search tool ($10 per 1,000 searches), as published in December 2026.
    ``prices_for`` gives those of another provider."""

    input_per_mtok: Decimal = Decimal("0.10")
    output_per_mtok: Decimal = Decimal("0.50")
    per_search: Decimal = Decimal("0.01")
    # Search results are billed as input tokens. The client does not report how many, so this
    # is an estimate for one search's results.
    search_input_tokens: int = 10_000

    def model_cost(self, input_tokens: int, output_tokens: int) -> Decimal:
        return (
            input_tokens * self.input_per_mtok + output_tokens * self.output_per_mtok
        ) / _MILLION

    def search_cost(self, searches: int, input_tokens: int, output_tokens: int) -> Decimal:
        """``searches`` searches, plus the tokens of the prompt, the results and the answer."""
        return searches * self.per_search + self.model_cost(input_tokens, output_tokens)


def prices_for(name: str | None) -> Prices:
    """A provider's list prices. A local model costs nothing."""
    listed = PROVIDERS[name if name in PROVIDERS else choice.DEFAULT].prices
    return Prices(listed.input, listed.output, listed.search or Decimal(0))


@dataclass(frozen=True, slots=True)
class Usage:
    """What was used. Counts are exact; tokens and cost are estimates."""

    model_calls: int = 0
    searches: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost: Decimal = Decimal(0)

    def __add__(self, other: Usage) -> Usage:
        return Usage(*(getattr(self, f.name) + getattr(other, f.name) for f in fields(self)))

    def __sub__(self, other: Usage) -> Usage:
        return Usage(*(getattr(self, f.name) - getattr(other, f.name) for f in fields(self)))


class BudgetExhausted(Exception):  # noqa: N818 - the name says what happened
    """The next call might pass the cap, so it was not made.

    Not a ``ModelError``: code that treats a failed model call as "nothing found" must not treat
    the end of the money the same way.
    """


def _amount(value: Decimal | str | int) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, Decimal | str | int):
        raise ValueError("a limit is a Decimal, a string or a whole number of dollars")
    amount = Decimal(value)
    if not amount.is_finite() or amount < 0:
        raise ValueError("a limit is zero or more dollars")
    return amount


class Budget:
    """At most ``limit`` dollars of model and search use.

    Without ``prices``, each client is priced as the provider in use when it is wrapped, so a change
    of provider in the middle of a long run is priced right. ``prices``, when given, are used for
    all of it, or for the model alone when ``search_prices`` are given too.
    """

    def __init__(
        self,
        limit: Decimal | str | int,
        *,
        prices: Prices | None = None,
        search_prices: Prices | None = None,
        spent: Usage | None = None,
    ) -> None:
        self.limit = _amount(limit)
        self.prices = prices
        self.search_prices = search_prices or prices
        self._spent = spent or Usage()

    @property
    def spent(self) -> Usage:
        return self._spent

    @property
    def remaining(self) -> Decimal:
        return max(Decimal(0), self.limit - self._spent.cost)

    def require(self, cost: Decimal) -> None:
        """Raise ``BudgetExhausted`` unless ``cost`` more still fits under the cap."""
        if self._spent.cost + cost > self.limit:
            raise BudgetExhausted("the budget cap is reached")

    def charge(self, usage: Usage) -> None:
        self._spent = self._spent + usage


def budget_for(limit: Decimal | str | int, *, writing: str, search: str | None) -> Budget:
    """A budget for two named providers, whatever is chosen in the app."""
    for name in (writing, search):
        if name is not None and name not in PROVIDERS:
            raise ValueError("no such provider")
    return Budget(limit, prices=prices_for(writing), search_prices=prices_for(search))


class MeteredClient:
    """A model client that asks the budget before each call and charges it after.

    The prices are those of the provider chosen when it is made, so wrap a client as it is made.
    """

    def __init__(self, inner: ModelClient, budget: Budget) -> None:
        self._inner = inner
        self._budget = budget
        self._prices = budget.prices or prices_for(choice.current().writing)

    def complete_json(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        return self._metered(
            lambda: self._inner.complete_json(prompt, schema),
            sent=SYSTEM_PROMPT + prompt + json.dumps(schema),
            attempts=MODEL_ATTEMPTS,
            received=json.dumps,
        )

    def complete_text(self, prompt: str) -> str:
        return self._metered(
            lambda: self._inner.complete_text(prompt),
            sent=TEXT_SYSTEM_PROMPT + prompt,
            received=str,
        )

    def next_turn(self, conversation: Sequence[Entry], tools: Sequence[ToolSpec]) -> Turn:
        offered = [(tool.name, tool.description, tool.input_schema) for tool in tools]
        said = "".join(_written(entry) for entry in conversation)
        return self._metered(
            lambda: self._inner.next_turn(conversation, tools),
            sent=TEXT_SYSTEM_PROMPT + json.dumps(offered) + said,
            received=_written,
        )

    def _metered(
        self, ask: Callable[[], T], *, sent: str, received: Callable[[T], str], attempts: int = 1
    ) -> T:
        prices, tokens = self._prices, estimate_tokens(sent)
        worst_in, worst_out = attempts * tokens, attempts * MODEL_MAX_TOKENS
        worst = prices.model_cost(worst_in, worst_out)
        self._budget.require(worst)
        try:
            answer = ask()
        except BaseException:
            self._budget.charge(Usage(1, 0, worst_in, worst_out, worst))
            raise
        got = estimate_tokens(received(answer))
        self._budget.charge(Usage(1, 0, tokens, got, prices.model_cost(tokens, got)))
        return answer


def _written(entry: Entry) -> str:
    """What one part of a conversation holds, as text to count."""
    if isinstance(entry, UserText):
        return entry.text
    if isinstance(entry, ToolResult):
        return entry.name + entry.content
    calls = json.dumps([(call.name, call.arguments) for call in entry.calls], default=str)
    # What the service sent goes back to it unchanged, and can hold more than Medici reads.
    return max(entry.text + calls, json.dumps(entry.raw, default=str), key=len)


class MeteredSearch:
    """A web search client that asks the budget before each search and charges it after."""

    def __init__(self, inner: SearchClient, budget: Budget) -> None:
        self._inner = inner
        self._budget = budget
        self._prices = budget.search_prices or prices_for(choice.current().search)

    def search(self, prompt: str, *, max_searches: int) -> SearchAnswer:
        prices = self._prices
        sent = SEARCH_OVERHEAD_TOKENS + estimate_tokens(prompt)

        def tokens_in(searches: int) -> int:
            return sent + searches * prices.search_input_tokens

        worst = prices.search_cost(max_searches, tokens_in(max_searches), SEARCH_MAX_TOKENS)
        self._budget.require(worst)
        try:
            answer = self._inner.search(prompt, max_searches=max_searches)
        except BaseException:
            used = Usage(0, max_searches, tokens_in(max_searches), SEARCH_MAX_TOKENS, worst)
            self._budget.charge(used)
            raise
        received = estimate_tokens(answer.text)
        cost = prices.search_cost(answer.searches, tokens_in(answer.searches), received)
        self._budget.charge(Usage(0, answer.searches, tokens_in(answer.searches), received, cost))
        return answer
