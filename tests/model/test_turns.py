"""The order a conversation with tools must have, the same for every provider."""

from __future__ import annotations

import pytest

from medici.model import FakeModelClient
from medici.model.turns import ToolCall, ToolResult, ToolSpec, Turn, UserText, grouped

ASK = UserText("Which roles are open?")
CALL = Turn("", (ToolCall("a", "list", {}), ToolCall("b", "list", {})))


def test_the_results_of_one_turn_stay_together():
    one, two = ToolResult("a", "list", "x"), ToolResult("b", "list", "y")
    assert grouped([ASK, CALL, one, two]) == [ASK, CALL, [one, two]]


@pytest.mark.parametrize(
    "talk",
    [
        [],
        [ASK, Turn("Done.")],
        [ASK, CALL, ToolResult("a", "list", "x")],
        [ASK, CALL, ToolResult("a", "list", "x"), UserText("and?")],
        [ASK, ToolResult("a", "list", "x")],
        [ASK, CALL, ToolResult("a", "list", "x"), ToolResult("a", "list", "x")],
    ],
)
def test_a_conversation_a_service_would_refuse_is_refused_here(talk):
    with pytest.raises(ValueError):
        grouped(talk)


def test_the_fake_answers_text_and_turns():
    fake = FakeModelClient(["Hello.", Turn("Done.")])
    assert fake.complete_text("say hello") == "Hello."
    assert fake.next_turn([ASK], [ToolSpec("list", "", {"type": "object"})]).text == "Done."
    assert fake.conversations == [(ASK,)]
