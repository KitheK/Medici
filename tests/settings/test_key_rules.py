"""The three keys: where each comes from, and what may be done with it."""

from __future__ import annotations

import pytest

from medici.discovery.search import AnthropicSearchClient
from medici.model.anthropic_client import AnthropicModelClient
from medici.model.client import ModelError, TransportError
from medici.model.config import client_from_env
from medici.settings import keys
from medici.settings.keys import Key, KeyRefused
from medici.store.suppression import suppression_key_from_env

STORED = "invented-stored-key"
TERMINAL = "invented-terminal-key"
OPT_OUT = "t" * 40


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    monkeypatch.setenv("MEDICI_KEYS_DIR", str(tmp_path / "keys"))
    for name in (
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY",
        "GEMINI_API_KEY",
        "MEDICI_LOGO_KEY",
        "MEDICI_SUPPRESSION_KEY",
        "MEDICI_SUPPRESSION_KEY_FILE",
        "MEDICI_MODEL_PROVIDER",
        "MEDICI_MODEL",
    ):
        monkeypatch.delenv(name, raising=False)


def refused(code, call, *args, **kwargs):
    with pytest.raises(KeyRefused) as caught:
        call(*args, **kwargs)
    assert caught.value.code == code
    return str(caught.value)


@pytest.mark.parametrize(
    "make",
    [client_from_env, AnthropicModelClient.from_env, AnthropicSearchClient.from_env],
)
def test_a_stored_key_is_used_at_once_and_the_terminal_wins(make, monkeypatch):
    with pytest.raises(ModelError, match="ANTHROPIC_API_KEY is missing"):
        make()
    keys.save("anthropic", STORED)
    assert make()._api_key == STORED
    monkeypatch.setenv("ANTHROPIC_API_KEY", TERMINAL)
    assert make()._api_key == TERMINAL
    monkeypatch.setenv("ANTHROPIC_API_KEY", " ")
    assert make()._api_key == STORED


def test_a_given_environment_is_all_that_is_read():
    keys.save("anthropic", STORED)
    with pytest.raises(ModelError):
        client_from_env({})


def test_the_state_says_where_a_key_comes_from(monkeypatch):
    assert keys.state("logos") == Key("logos", "not_set", None)
    assert keys.save("logos", f"  {STORED}\n") == Key("logos", "set", "medici")
    monkeypatch.setenv("MEDICI_LOGO_KEY", TERMINAL)
    assert keys.state("logos") == Key("logos", "set", "terminal")
    assert keys.delete("logos") == Key("logos", "set", "terminal")
    monkeypatch.delenv("MEDICI_LOGO_KEY")
    assert keys.state("logos") == Key("logos", "not_set", None)


@pytest.mark.parametrize("value", ["", "  ", "short", "two words here", "x" * 501, "ключ-ключ", 5])
@pytest.mark.privacy
def test_a_value_that_cannot_be_a_key_is_refused_without_repeating_it(value):
    message = refused("invalid", keys.save, "logos", value)
    assert not str(value).strip() or str(value) not in message
    assert keys.state("logos").state == "not_set"


def test_the_opt_out_key_is_made_once_and_then_left_alone():
    assert keys.create("opt_outs", opt_outs_exist=False) == Key("opt_outs", "set", "medici")
    made = suppression_key_from_env()
    assert len(made) >= 32
    refused("already_set", keys.create, "opt_outs", opt_outs_exist=False)
    refused("fixed", keys.save, "opt_outs", OPT_OUT)
    refused("fixed", keys.delete, "opt_outs")
    refused("fixed", keys.test, "opt_outs")
    assert suppression_key_from_env() == made


def test_a_lost_opt_out_key_is_never_replaced_by_a_new_one():
    assert keys.state("opt_outs", opt_outs_exist=True) == Key("opt_outs", "lost", None)
    refused("lost", keys.create, "opt_outs", opt_outs_exist=True)
    with pytest.raises(RuntimeError, match="MEDICI_SUPPRESSION_KEY"):
        suppression_key_from_env()


def test_an_opt_out_key_that_cannot_be_read_counts_as_lost(tmp_path):
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys" / "opt_outs.key").write_bytes(b"\xff\xfe")
    assert keys.state("opt_outs").state == "lost"
    refused("lost", keys.create, "opt_outs", opt_outs_exist=False)
    with pytest.raises(RuntimeError, match="cannot be read"):
        suppression_key_from_env()


def test_the_terminals_opt_out_key_wins(monkeypatch, tmp_path):
    keys.create("opt_outs", opt_outs_exist=False)
    monkeypatch.setenv("MEDICI_SUPPRESSION_KEY", OPT_OUT)
    assert suppression_key_from_env() == OPT_OUT.encode()
    assert keys.state("opt_outs") == Key("opt_outs", "set", "terminal")
    monkeypatch.delenv("MEDICI_SUPPRESSION_KEY")
    (tmp_path / "mounted").write_text(OPT_OUT + "\n")
    monkeypatch.setenv("MEDICI_SUPPRESSION_KEY_FILE", str(tmp_path / "mounted"))
    assert suppression_key_from_env() == OPT_OUT.encode()


def test_a_bad_opt_out_key_in_the_terminal_is_not_hidden(monkeypatch):
    monkeypatch.setenv("MEDICI_SUPPRESSION_KEY", "too-short")
    assert keys.state("opt_outs") == Key("opt_outs", "not_set", "terminal")
    refused("already_set", keys.create, "opt_outs", opt_outs_exist=False)


def test_only_the_opt_out_key_can_be_created_and_names_are_fixed():
    refused("fixed", keys.create, "logos", opt_outs_exist=False)
    for call in (keys.state, keys.delete, keys.test):
        refused("unknown", call, "other")


@pytest.mark.parametrize(
    ("status", "result"),
    [
        (200, "accepted"),
        (401, "refused"),
        (403, "refused"),
        (429, "unreachable"),
        (500, "unreachable"),
    ],
)
@pytest.mark.parametrize(
    ("name", "host", "header"),
    [
        ("anthropic", "https://api.anthropic.com/v1/models?limit=1", "x-api-key"),
        ("openai", "https://api.openai.com/v1/models", "authorization"),
        (
            "gemini",
            "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
            "x-goog-api-key",
        ),
        ("logos", "https://api.logo.dev/v2/search?q=logo.dev", "Authorization"),
    ],
)
@pytest.mark.privacy
def test_a_key_is_tested_with_one_fixed_question(name, host, header, status, result):
    keys.save(name, STORED)
    asked = []

    def ask(url, headers):
        asked.append((url, headers))
        return status

    assert keys.test(name, ask=ask) == result
    ((url, headers),) = asked
    assert url == host  # a fixed address: no model runs, and nothing about the user is in it
    assert STORED in headers[header] and STORED not in url


def test_gemini_answers_400_to_a_wrong_key():
    keys.save("gemini", STORED)
    assert keys.test("gemini", ask=lambda _url, _headers: 400) == "refused"
    keys.save("openai", STORED)
    assert keys.test("openai", ask=lambda _url, _headers: 400) == "unreachable"


def test_testing_needs_a_key_and_survives_no_network():
    refused("not_set", keys.test, "logos")
    keys.save("logos", STORED)

    def offline(_url, _headers):
        raise TransportError("no network")

    assert keys.test("logos", ask=offline) == "unreachable"
