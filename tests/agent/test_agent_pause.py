"""E9-2: a tool that saves runs only after a person says yes."""

from __future__ import annotations

from medici.agent.pause import SaveRequest, ask_on_terminal, deny_all, guarded
from medici.agent.tools import Tool

REQUEST = SaveRequest(tool="research_listing", arguments={"listing_id": 7}, what="Save for 7")


def _saving_tool(calls: list[dict]) -> Tool:
    def run(arguments: dict) -> dict:
        calls.append(arguments)
        return {"saved": 1}

    return Tool(
        name="research_listing",
        description="Research one listing and save its people.",
        input_schema={"type": "object", "properties": {"listing_id": {"type": "integer"}}},
        run=run,
        saves=True,
        describe=lambda arguments: f"Research listing {arguments['listing_id']} and save",
    )


def test_nobody_is_there_to_say_yes_by_default():
    assert deny_all(REQUEST) is False


def test_the_terminal_pause_shows_what_will_be_saved_and_waits_for_a_yes():
    shown: list[str] = []
    assert ask_on_terminal(REQUEST, ask=lambda _q: "yes", show=shown.append) is True
    assert any("Save for 7" in line for line in shown)
    for answer in ("", "n", "no", "maybe", "Y es"):
        assert ask_on_terminal(REQUEST, ask=lambda _q, a=answer: a, show=shown.append) is False
    assert ask_on_terminal(REQUEST, ask=lambda _q: " Y ", show=shown.append) is True


def test_a_closed_terminal_is_a_no():
    def closed(_question: str) -> str:
        raise EOFError

    assert ask_on_terminal(REQUEST, ask=closed, show=lambda _line: None) is False


def test_a_guarded_tool_asks_first_and_runs_only_on_yes():
    calls: list[dict] = []
    asked: list[SaveRequest] = []

    def approve(request: SaveRequest) -> bool:
        asked.append(request)
        return True

    tool = guarded(_saving_tool(calls), approve)
    assert tool.run({"listing_id": 7}) == {"saved": 1}
    assert calls == [{"listing_id": 7}]
    assert asked == [
        SaveRequest(
            tool="research_listing",
            arguments={"listing_id": 7},
            what="Research listing 7 and save",
        )
    ]


def test_a_guarded_tool_does_nothing_on_no():
    calls: list[dict] = []
    tool = guarded(_saving_tool(calls), deny_all)
    assert tool.run({"listing_id": 7}) == {"status": "declined", "saved": False}
    assert calls == []


def test_an_approver_that_fails_is_a_no():
    calls: list[dict] = []

    def broken(_request: SaveRequest) -> bool:
        raise RuntimeError("the window closed")

    assert guarded(_saving_tool(calls), broken).run({"listing_id": 7})["status"] == "declined"
    assert calls == []


def test_only_true_is_a_yes():
    calls: list[dict] = []
    for answer in ("yes", 1, [True], None):
        tool = guarded(_saving_tool(calls), lambda _r, a=answer: a)
        assert tool.run({"listing_id": 7})["status"] == "declined"
    assert calls == []


def test_a_tool_that_does_not_save_is_not_paused():
    calls: list[dict] = []
    plain = Tool(
        name="read_listing",
        description="Read a listing.",
        input_schema={"type": "object"},
        run=lambda arguments: calls.append(arguments) or {"ok": True},
    )
    assert guarded(plain, deny_all) is plain


def test_the_terminal_pause_strips_control_characters():
    shown: list[str] = []
    request = SaveRequest(tool="research_listing", arguments={}, what="Save\x1b[2J\rfor 7\n")
    ask_on_terminal(request, ask=lambda _q: "no", show=shown.append)
    assert shown == ["Medici wants to: Save [2J for 7 "]


def test_a_declined_request_is_not_asked_again():
    calls: list[dict] = []
    asked: list[SaveRequest] = []
    tool = guarded(_saving_tool(calls), lambda r: asked.append(r) or False)
    for _ in range(3):
        assert tool.run({"listing_id": 7})["status"] == "declined"
    assert len(asked) == 1
    tool.run({"listing_id": 8})  # a different request is asked
    assert len(asked) == 2 and calls == []
