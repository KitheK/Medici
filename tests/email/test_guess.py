"""The public guess: always labelled, with the MX result attached."""

import dataclasses

import pytest

import medici.email as email_step
from medici.email import EmailGuess, NoGuess, guess_email
from medici.fetch import Page

DOMAIN = "brightloom.example.test"
URL = "http://127.0.0.1:8765/team/"
PAGES = [
    Page(
        f"Marisol Quenby\nmarisol.quenby@{DOMAIN}\nInes Calderbrook\nines.calderbrook@{DOMAIN}",
        URL,
        0.0,
    )
]


@pytest.mark.parametrize("has_mx", [True, False, None])
def test_every_guess_is_unverified_and_carries_the_mx_result(has_mx):
    asked = []

    def mx_lookup(domain):
        asked.append(domain)
        return has_mx

    guess = guess_email("Tobias Wrenfield", DOMAIN.upper(), PAGES, mx_lookup=mx_lookup)
    assert guess == EmailGuess(
        address=f"tobias.wrenfield@{DOMAIN}",
        label="unverified",
        evidence_urls=(URL,),
        has_mx=has_mx,
    )
    assert asked == [DOMAIN]


def test_no_guess_makes_no_dns_query():
    def mx_lookup(domain):
        raise AssertionError("looked up without a guess")

    assert isinstance(guess_email("Tobias", DOMAIN, PAGES, mx_lookup=mx_lookup), NoGuess)
    assert isinstance(guess_email("Tobias Wrenfield", DOMAIN, [], mx_lookup=mx_lookup), NoGuess)


@pytest.mark.parametrize("label", ["verified", "", "Unverified", None])
def test_a_guess_cannot_be_built_with_another_label(label):
    with pytest.raises(ValueError):
        EmailGuess(f"tobias.wrenfield@{DOMAIN}", label, (URL,), True)


def test_a_guess_cannot_be_relabelled():
    guess = guess_email("Tobias Wrenfield", DOMAIN, PAGES, mx_lookup=lambda _: True)
    with pytest.raises(dataclasses.FrozenInstanceError):
        guess.label = "verified"
    with pytest.raises(ValueError):
        dataclasses.replace(guess, label="verified")


def test_public_names():
    assert {"EmailGuess", "NoGuess", "guess_email", "lookup_mx"} <= set(email_step.__all__)
