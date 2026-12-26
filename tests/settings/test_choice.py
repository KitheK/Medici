"""Which provider writes and which one searches."""

from __future__ import annotations

import json

import pytest

from medici.discovery.choose import search_from_env
from medici.discovery.search import AnthropicSearchClient
from medici.model.client import ModelError
from medici.settings import choice, keys
from medici.settings.choice import Choice, ChoiceRefused


@pytest.fixture(autouse=True)
def folder(monkeypatch, tmp_path):
    monkeypatch.setenv("MEDICI_KEYS_DIR", str(tmp_path))
    for name in ("MEDICI_MODEL_PROVIDER", "MEDICI_SEARCH_PROVIDER", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


def test_at_first_anthropic_does_both():
    assert choice.current() == Choice("anthropic", "anthropic")


def test_a_choice_is_kept_and_can_be_forgotten(folder):
    choice.save("openai", "anthropic")
    assert choice.current() == Choice("openai", "anthropic")
    choice.save("openai", None)
    assert choice.current().search is None
    choice.forget()
    assert choice.current() == Choice("anthropic", "anthropic")


@pytest.mark.parametrize(
    ("writing", "search"),
    [
        ("local", None),
        ("nobody", None),
        (None, None),
        (["openai"], None),
        ("openai", "gemini"),
        ("openai", "local"),
        ("openai", "nobody"),
        ("openai", 5),
    ],
)
def test_only_listed_providers_that_can_do_it_are_accepted(folder, writing, search):
    with pytest.raises(ChoiceRefused) as caught:
        choice.save(writing, search)
    assert caught.value.code == "invalid"
    assert list(folder.iterdir()) == []


def test_gemini_needs_the_users_word_once():
    with pytest.raises(ChoiceRefused) as caught:
        choice.save("gemini", None)
    assert caught.value.code == "agreement_needed"
    choice.save("gemini", None, ["gemini"])
    choice.save("anthropic", "anthropic")
    assert choice.save("gemini", "anthropic").writing == "gemini"


def test_the_terminal_wins_and_never_adds_a_search_nobody_chose(monkeypatch):
    choice.save("openai", "openai")
    monkeypatch.setenv("MEDICI_MODEL_PROVIDER", "gemini")
    assert choice.current() == Choice("gemini", None, source="terminal")
    monkeypatch.setenv("MEDICI_SEARCH_PROVIDER", "anthropic")
    assert choice.current().search == "anthropic"
    monkeypatch.setenv("MEDICI_SEARCH_PROVIDER", "none")
    assert choice.current().search is None


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        "{",
        '{"writing": "local", "search": null, "agreed": []}',
        '{"writing": "openai", "search": "gemini", "agreed": []}',
        '{"writing": "openai"}',
        '{"writing": ["openai"], "search": null, "agreed": []}',
    ],
)
def test_a_damaged_file_means_nothing_was_chosen(folder, text):
    (folder / "providers.json").write_text(text)
    assert choice.current() == Choice("anthropic", "anthropic")


@pytest.mark.privacy
def test_the_file_holds_no_key(folder):
    keys.save("openai", "invented-openai-key-1")
    choice.save("gemini", "openai", ["gemini", "invented-openai-key-1", 5])
    kept = json.loads((folder / "providers.json").read_text())
    assert kept == {"writing": "gemini", "search": "openai", "agreed": ["gemini"]}


def test_the_search_client_is_the_chosen_ones_or_none(monkeypatch):
    with pytest.raises(ModelError, match="ANTHROPIC_API_KEY is missing"):
        search_from_env()
    keys.save("anthropic", "invented-anthropic-key")
    first, second = search_from_env(), search_from_env()
    assert isinstance(first, AnthropicSearchClient) and first is not second  # one for a listing
    choice.save("openai", None)
    assert search_from_env() is None
    choice.save("openai", "openai")
    with pytest.raises(ModelError, match="OPENAI_API_KEY is missing"):  # and not Anthropic's
        search_from_env()


@pytest.mark.privacy
@pytest.mark.parametrize("name", ["gemini", "pasted-secret"])
def test_a_provider_that_cannot_search_is_refused_without_repeating_it(monkeypatch, name):
    monkeypatch.setenv("MEDICI_SEARCH_PROVIDER", name)
    with pytest.raises(ModelError) as caught:
        search_from_env()
    assert "pasted-secret" not in str(caught.value)
