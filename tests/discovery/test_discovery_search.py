"""The web search client, with a fake HTTP function. No network."""

from __future__ import annotations

import logging

import larkspur
import pytest
from larkspur import FakeApi, response, search_blocks, text_block

from medici.discovery import (
    MAX_SEARCHES_PER_LISTING,
    AnthropicSearchClient,
    SearchLimitError,
    find_formats,
    find_people,
)
from medici.model import ModelError, TransportError


def client_for(api: FakeApi) -> AnthropicSearchClient:
    return AnthropicSearchClient(api_key="test-key", post_json=api)


def one_search(number: int = 1, text: str = "done") -> dict:
    return response([*search_blocks(number), text_block(text)], billed=1)


def test_request_uses_haiku_and_only_the_web_search_tool():
    api = FakeApi(one_search())
    client_for(api).search("find people", max_searches=3)
    assert api.urls == ["https://api.anthropic.com/v1/messages"]
    body = api.bodies[0]
    assert body["model"] == "claude-haiku-5-5"
    assert body["tools"] == [
        {
            "type": "web_search_20250305",
            "name": "web_search",
            "max_uses": 3,
            "allowed_callers": ["direct"],
        }
    ]
    assert body["messages"] == [{"role": "user", "content": "find people"}]
    # Citations and structured outputs cannot be combined.
    assert "output_config" not in body


def test_answer_keeps_text_and_citations_apart_and_unchanged():
    api = FakeApi(
        response([*search_blocks(1), text_block("PERSON | "), text_block("x", larkspur.MARA)])
    )
    answer = client_for(api).search("q", max_searches=1)
    assert answer.text == "PERSON | x"
    assert answer.citations == (larkspur.cite(larkspur.MARA),)
    assert answer.searches == 1


def test_malformed_citations_are_ignored():
    block = text_block("x", larkspur.MARA)
    no_title = dict(block["citations"][0], title=None)
    block["citations"] += [
        {"type": "web_search_result_location", "url": 3, "title": "t", "cited_text": "c"},
        {"type": "char_location", "cited_text": "c"},
        "nonsense",
        no_title,
    ]
    answer = client_for(FakeApi(response([block]))).search("q", max_searches=1)
    assert [c.title for c in answer.citations] == [larkspur.MARA[1], ""]


def test_pause_turn_sends_every_paused_message_back_unchanged():
    first = [{"type": "thinking", "thinking": "", "signature": "s"}, *search_blocks(1)]
    second = [*search_blocks(2), text_block("part one ", larkspur.MARA)]
    api = FakeApi(
        response(first, stop_reason="pause_turn", billed=1),
        response(second, stop_reason="pause_turn", billed=1),
        response([text_block("part two", larkspur.OREN)]),
    )
    answer = client_for(api).search("q", max_searches=3)
    assert api.bodies[2]["messages"] == [
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": first},
        {"role": "assistant", "content": second},
    ]
    # The API counts earlier searches of the turn itself, so the tool must not change.
    assert api.bodies[0]["tools"] == api.bodies[1]["tools"] == api.bodies[2]["tools"]
    assert answer.text == "part one part two"
    assert len(answer.citations) == 2
    assert answer.searches == 2


def test_endless_pauses_stop():
    api = FakeApi(*[response([], stop_reason="pause_turn") for _ in range(50)])
    with pytest.raises(ModelError, match="pausing"):
        client_for(api).search("q", max_searches=1)
    assert len(api.bodies) < 10


def test_pausing_past_the_limit_is_not_continued():
    blocks = [b for n in range(3) for b in search_blocks(n)]
    api = FakeApi(response(blocks, stop_reason="pause_turn", billed=3), one_search())
    with pytest.raises(SearchLimitError):
        client_for(api).search("q", max_searches=2)
    assert len(api.bodies) == 1


@pytest.mark.parametrize("reason", ["max_tokens", "refusal", "tool_use", None])
def test_unfinished_answers_are_errors(reason):
    api = FakeApi(response([text_block("half")], stop_reason=reason))
    with pytest.raises(ModelError):
        client_for(api).search("q", max_searches=1)


def test_a_search_error_inside_a_200_response_is_an_error():
    api = FakeApi(response([*search_blocks(1, error="unavailable"), text_block("Sorry")]))
    with pytest.raises(ModelError, match="unavailable"):
        client_for(api).search("q", max_searches=1)


def test_unknown_error_codes_are_not_repeated():
    api = FakeApi(response(search_blocks(1, error="Mara Quill")))
    with pytest.raises(ModelError) as caught:
        client_for(api).search("q", max_searches=1)
    assert "Mara" not in str(caught.value)


def test_one_failed_search_does_not_lose_the_others():
    api = FakeApi(
        response(
            [
                *search_blocks(1),
                *search_blocks(2, error="too_many_requests"),
                *search_blocks(3, error="max_uses_exceeded"),
                text_block("x", larkspur.MARA),
            ],
            billed=1,
        )
    )
    answer = client_for(api).search("q", max_searches=2)
    assert len(answer.citations) == 1
    assert answer.searches == 2  # the refused third search never ran


def test_total_per_client_is_five_however_it_is_asked():
    blocks = [b for n in range(4) for b in search_blocks(n)]
    api = FakeApi(response([*blocks, text_block("x")], billed=4), one_search(9))
    client = client_for(api)
    client.search("q", max_searches=1000)
    client.search("q", max_searches=1000)
    assert MAX_SEARCHES_PER_LISTING == 5
    assert [b["tools"][0]["max_uses"] for b in api.bodies] == [5, 1]
    with pytest.raises(SearchLimitError):
        client.search("q", max_searches=1)
    assert len(api.bodies) == 2


def test_billed_count_is_used_when_it_is_higher():
    client = client_for(FakeApi(response([text_block("x")], billed=5)))
    client.search("q", max_searches=5)
    with pytest.raises(SearchLimitError):
        client.search("q", max_searches=1)


def test_a_failed_request_counts_as_all_the_searches_it_was_allowed():
    client = client_for(FakeApi(TransportError("anthropic HTTP 500")))
    with pytest.raises(TransportError):
        client.search("q", max_searches=5)
    with pytest.raises(SearchLimitError):
        client.search("q", max_searches=1)


@pytest.mark.parametrize("bad", [0, -1, True, "5"])
def test_bad_limits_are_refused_before_any_request(bad):
    api = FakeApi(one_search())
    with pytest.raises(ValueError):
        client_for(api).search("q", max_searches=bad)
    assert api.bodies == []


def test_people_and_formats_together_ask_for_at_most_five():
    api = FakeApi(one_search(1), one_search(2))
    client = client_for(api)
    find_people(larkspur.POSTING, client)
    find_formats("Larkspur Imaging", "larkspur.example.test", client)
    assert len(api.bodies) == 2
    assert sum(b["tools"][0]["max_uses"] for b in api.bodies) <= 5


@pytest.mark.parametrize("cause", [TimeoutError("Mara Quill"), ValueError("test-key Mara Quill")])
def test_low_level_errors_do_not_carry_names_or_the_key(cause):
    with pytest.raises(TransportError) as caught:
        client_for(FakeApi(cause)).search("q", max_searches=1)
    assert "Mara" not in str(caught.value) and "test-key" not in str(caught.value)
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("reply", [[], {"content": "x", "stop_reason": "end_turn"}])
def test_unexpected_shapes_are_errors(reply):
    with pytest.raises(ModelError):
        client_for(FakeApi(reply)).search("q", max_searches=1)


@pytest.mark.privacy
def test_logs_hold_counts_only(caplog):
    api = FakeApi(response([*search_blocks(1), text_block(larkspur.PEOPLE_TEXT, larkspur.MARA)]))
    with caplog.at_level(logging.DEBUG):
        find_people(larkspur.POSTING, client_for(api))
    assert "searches=1" in caplog.text
    for private in ("Mara", "Quill", "Larkspur", "profiles.example.test", "test-key"):
        assert private not in caplog.text


def test_from_env(monkeypatch):
    monkeypatch.delenv("MEDICI_MODEL_PROVIDER", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(ModelError, match="ANTHROPIC_API_KEY"):
        AnthropicSearchClient.from_env()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert "test-key" not in repr(AnthropicSearchClient.from_env())
    # Someone who chose a local model must not have searches sent to Anthropic.
    monkeypatch.setenv("MEDICI_MODEL_PROVIDER", "local")
    with pytest.raises(ModelError, match="MEDICI_MODEL_PROVIDER"):
        AnthropicSearchClient.from_env()
