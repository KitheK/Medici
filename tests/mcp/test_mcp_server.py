"""The protocol, with invented tools: both ways an app may speak, and every way to say no."""

from __future__ import annotations

import base64
import copy
import json
from dataclasses import dataclass, field

import pytest

from medici.mcp.server import MODERN, SUPPORTED, Server

VERSION = "io.modelcontextprotocol/protocolVersion"
ABLE = "io.modelcontextprotocol/clientCapabilities"
SECRET = "Tamsin Rook, tamsin@example.test"


class Problem(Exception):
    pass


@dataclass
class Question:
    question: str
    where: str
    digest: str


@dataclass
class World:
    """Two invented tools: one reads, and one deletes a list after a yes to exactly that list."""

    people: list[str] = field(default_factory=lambda: ["a", "b"])
    now: float = 0.0
    sent: list[dict] = field(default_factory=list)

    def look(self, arguments, confirmed=False, *, digest=None):
        if arguments.get("fail") == "problem":
            raise Problem("There is no such role.")
        if arguments.get("fail"):
            raise RuntimeError(SECRET)
        return {"people": list(self.people)}

    def forget(self, arguments, confirmed=False, *, digest=None):
        state = ",".join(self.people)
        if not confirmed or digest != state:
            return Question(f"Delete {len(self.people)} people?", "Saved people", state)
        self.people.clear()
        return {"deleted": True}

    def server(self) -> Server:
        return Server(
            {
                "look": Tool("look", ("read",), self.look),
                "forget": Tool("forget", ("delete",), self.forget),
            },
            self.sent.append,
            version="1",
            needs=(Problem, Question),
            clock=lambda: self.now,
        )


@dataclass
class Tool:
    name: str
    effects: tuple
    run: object
    title: str = "A title"
    description: str = "What it does."
    input_schema: dict = field(default_factory=lambda: {"type": "object"})


@pytest.fixture
def world():
    return World()


class App:
    """An app that speaks one of the two ways."""

    def __init__(self, world, *, modern: bool, asks: bool = True) -> None:
        self.world, self.modern, self.server = world, modern, world.server()
        self.able = {"elicitation": {"form": {}}} if asks else {}
        self.count = 0
        if not modern:
            self.request(
                "initialize", protocolVersion="2025-06-18", capabilities=self.able, clientInfo={}
            )
            self.server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def request(self, method, **params):
        self.count += 1
        if self.modern:
            params["_meta"] = {VERSION: MODERN, ABLE: self.able}
        before = len(self.world.sent)
        message = {"jsonrpc": "2.0", "id": self.count, "method": method, "params": params}
        self.server.handle(json.loads(json.dumps(message)))
        assert len(self.world.sent) == before + 1
        return self.world.sent[-1]

    def call(self, name, arguments=None, **more):
        return self.request("tools/call", name=name, arguments=arguments or {}, **more)

    def forget(self, answer):
        """Ask to delete, and answer the question the way the app's user did."""
        reply = self.call("forget")
        if self.modern:
            asked = reply["result"]
            assert asked["resultType"] == "input_required"
            params = asked["inputRequests"]["confirm"]["params"]
            assert params["message"] == f"Delete {len(self.world.people)} people?"
            return self.call(
                "forget", inputResponses={"confirm": answer}, requestState=asked["requestState"]
            )["result"]
        assert reply["method"] == "elicitation/create"
        assert reply["params"]["message"] == f"Delete {len(self.world.people)} people?"
        self.server.handle({"jsonrpc": "2.0", "id": reply["id"], "result": answer})
        done = self.world.sent[-1]
        assert done["id"] == self.count  # the answer to the first call
        return done["result"]


@pytest.fixture(params=[True, False], ids=["modern", "legacy"])
def modern(request):
    return request.param


YES = {"action": "accept", "content": {"confirm": True}}


def said(result):
    return result["content"][0]["text"]


def test_an_app_lists_and_calls_tools_either_way(world, modern):
    app = App(world, modern=modern)
    tools = app.request("tools/list")["result"]["tools"]
    assert [tool["name"] for tool in tools] == ["forget", "look"]
    assert tools[0]["annotations"]["destructiveHint"] and tools[1]["annotations"]["readOnlyHint"]
    result = app.call("look")["result"]
    assert result["structuredContent"] == {"people": ["a", "b"]} == json.loads(said(result))
    assert not result["isError"]


def test_the_newer_way_needs_no_start_and_says_what_is_spoken(world):
    app = App(world, modern=True)
    found = app.request("server/discover")["result"]
    assert found["supportedVersions"] == list(SUPPORTED)
    assert (found["resultType"], found["cacheScope"]) == ("complete", "private")
    app.request = lambda *_a, **_k: None
    message = {"jsonrpc": "2.0", "id": 9, "method": "tools/list"}
    world.server().handle({**message, "params": {"_meta": {VERSION: "1900-01-01", ABLE: {}}}})
    error = world.sent[-1]["error"]
    assert (error["code"], error["data"]["supported"]) == (-32022, list(SUPPORTED))


@pytest.mark.parametrize(
    ("wanted", "agreed"),
    [("2025-11-25", "2025-11-25"), ("2025-06-18", "2025-06-18"), ("2024-11-05", "2025-11-25")],
)
def test_the_older_way_agrees_on_a_version(world, wanted, agreed):
    server = world.server()
    start = {"protocolVersion": wanted, "capabilities": {}}
    server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": start})
    assert world.sent[-1]["result"]["protocolVersion"] == agreed


@pytest.mark.privacy
def test_nothing_is_deleted_without_a_yes(world, modern):
    app = App(world, modern=modern)
    for answer in (
        {"action": "decline"},
        {"action": "cancel"},
        {"action": "accept"},
        {"action": "accept", "content": {}},
        {"action": "accept", "content": {"confirm": False}},
        {"action": "accept", "content": {"confirm": "true"}},
        {"action": "accept", "content": {"confirm": 1}},
        {},
        None,
        [],
        "yes",
    ):
        result = app.forget(answer)
        assert result["isError"] and "nothing was changed" in said(result)
        assert world.people == ["a", "b"]
    assert app.forget(YES)["structuredContent"] == {"deleted": True}
    assert world.people == []


@pytest.mark.privacy
def test_an_app_that_cannot_ask_changes_nothing_and_the_model_never_sees_the_question(
    world, modern
):
    app = App(world, modern=modern, asks=False)
    result = app.call("forget")["result"]
    assert result["isError"] and "Saved people" in said(result)
    assert "Delete 2 people" not in json.dumps(world.sent)
    assert world.people == ["a", "b"]


def test_a_yes_counts_only_for_what_was_asked(world, modern):
    app = App(world, modern=modern)
    reply = app.call("forget")
    world.people.append("c")  # changed while the user was reading
    if modern:
        state = reply["result"]["requestState"]
        again = app.call("forget", inputResponses={"confirm": YES}, requestState=state)["result"]
        assert again["resultType"] == "input_required"
        message = again["inputRequests"]["confirm"]["params"]["message"]
    else:
        app.server.handle({"jsonrpc": "2.0", "id": reply["id"], "result": YES})
        message = world.sent[-1]["params"]["message"]
    assert message == "Delete 3 people?"
    assert len(world.people) == 3


@pytest.mark.privacy
def test_a_signed_yes_cannot_be_changed_moved_kept_or_used_twice(world):
    app = App(world, modern=True)

    def state():
        return app.call("forget")["result"]["requestState"]

    def use(token, arguments=None):
        return app.call("forget", arguments, inputResponses={"confirm": YES}, requestState=token)[
            "result"
        ]

    raw = bytearray(base64.urlsafe_b64decode(state()))
    raw[-3] ^= 1
    old = state()
    for token in (base64.urlsafe_b64encode(raw).decode(), "", "x", "é", 5, None, {}):
        assert use(token)["resultType"] == "input_required"
    assert use(state(), {"other": 1})["resultType"] == "input_required"
    world.now += 601
    assert use(old)["resultType"] == "input_required"
    assert world.people == ["a", "b"]
    token = state()
    assert use(token)["structuredContent"] == {"deleted": True}
    world.people += ["a", "b"]  # the same list again
    assert use(token)["resultType"] == "input_required"
    other = App(world, modern=True)  # another run has another secret
    kept = state()
    app.server = other.server
    assert use(kept)["resultType"] == "input_required"


def test_a_question_left_open_too_long_is_closed(world):
    app = App(world, modern=False)
    reply = app.call("forget")
    world.now += 601
    app.server.handle({"jsonrpc": "2.0", "id": reply["id"], "result": YES})
    assert "too long" in said(world.sent[-1]["result"])
    before = len(world.sent)
    app.server.handle({"jsonrpc": "2.0", "id": reply["id"], "result": YES})  # and only once
    assert (len(world.sent), world.people) == (before, ["a", "b"])


def test_a_problem_is_a_result_the_model_can_read(world, modern):
    result = App(world, modern=modern).call("look", {"fail": "problem"})["result"]
    assert result["isError"] and said(result) == "There is no such role."


@pytest.mark.privacy
def test_an_unexpected_error_says_nothing_of_what_was_in_it(world, modern, caplog):
    caplog.set_level("DEBUG")
    reply = App(world, modern=modern).call("look", {"fail": "badly"})
    assert reply["error"]["code"] == -32603
    assert SECRET not in json.dumps(world.sent) + caplog.text


@pytest.mark.parametrize(
    ("message", "code"),
    [
        ([], -32600),
        ({"id": 1, "method": "ping"}, -32600),
        ({"jsonrpc": "2.0", "id": None, "method": "ping"}, -32600),
        ({"jsonrpc": "2.0", "id": True, "method": "ping"}, -32600),
        ({"jsonrpc": "2.0", "id": 1, "method": "ping", "params": []}, -32602),
        ({"jsonrpc": "2.0", "id": 1, "method": 5}, -32602),
        ({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, -32602),  # neither way started
    ],
)
def test_wrong_messages_get_the_protocols_errors(world, message, code):
    world.server().handle(message)
    assert world.sent[-1]["error"]["code"] == code


def test_unknown_methods_and_tools(world, modern):
    app = App(world, modern=modern)
    assert app.request("resources/list")["error"]["code"] == -32601
    for name in ("send_email", None, ["look"]):
        assert app.call(name)["error"]["code"] == -32602
    assert app.request("tools/call", name="look", arguments=[])["error"]["code"] == -32602


def test_a_cancelled_call_is_not_answered(world):
    app = App(world, modern=True)
    note = {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 7}}
    app.server.handle(note)
    params = {"name": "look", "arguments": {}, "_meta": {VERSION: MODERN, ABLE: {}}}
    before = copy.copy(world.sent)
    app.server.handle({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": params})
    assert world.sent == before
