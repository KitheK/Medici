"""Clean-up of names, companies, emails and profile URLs before hashing."""

from __future__ import annotations

import pytest

from medici.store.identity import (
    PersonKey,
    canonicalize_identifier,
    lookup_digests,
    opt_out_digests,
    person_from_identifier,
)

KEY = b"test-only-suppression-key-32-bytes-min!!"


def matches(opted_out: PersonKey, seen: PersonKey) -> bool:
    return bool(opt_out_digests(opted_out, KEY) & lookup_digests(seen, KEY))


@pytest.mark.parametrize(
    ("name", "company"),
    [
        ("  PAT   Opt ", "example robotics"),
        ("Pat Opt", "Example Robotics, Inc."),
        ("Pát Opt", "Example  Robotics Ltd"),
    ],
)
def test_spelling_variants_are_the_same_person(name, company):
    assert matches(PersonKey(name="Pat Opt", company="Example Robotics"), PersonKey(name, company))


def test_curly_and_straight_apostrophes_match():
    assert matches(PersonKey("Pat O'Test", "Example"), PersonKey("Pat O\u2019Test", "Example"))


def test_name_and_company_cannot_be_shifted_into_each_other():
    assert not matches(PersonKey("Pat Opt", "Example"), PersonKey("Pat", "Opt Example"))


def test_company_made_only_of_a_legal_suffix_is_kept():
    assert not matches(PersonKey("Pat Opt", "Limited"), PersonKey("Pat Opt", "Inc"))


def test_names_in_other_scripts_stay_distinct():
    assert not matches(PersonKey("रवि", "Example"), PersonKey("रव", "Example"))


@pytest.mark.parametrize(
    "raw",
    [
        "https://example.test/people/pat",
        "HTTP://www.Example.test/people/pat/",
        "example.test/people/pat",
    ],
)
def test_profile_url_forms_share_one_canonical_form(raw):
    assert canonicalize_identifier(raw) == "https://example.test/people/pat"


def test_query_strings_are_kept_because_they_can_name_the_person():
    one = canonicalize_identifier("https://example.test/profile?id=1")
    two = canonicalize_identifier("https://example.test/profile?id=2")
    assert one != two


def test_mailto_query_is_dropped():
    assert canonicalize_identifier("mailto:pat@example.test?subject=hi") == "pat@example.test"


@pytest.mark.parametrize(
    ("raw", "field"),
    [
        ("mailto:Pat@Example.test", "email"),
        ("https://social.example.test/@pat", "profile_url"),
        ("social.example.test/@pat", "profile_url"),
        ("Pat Opt", "name"),
    ],
)
def test_identifier_kind_is_recognised(raw, field):
    person = person_from_identifier(raw)
    assert [f for f in ("name", "email", "profile_url") if getattr(person, f)] == [field]


@pytest.mark.privacy
def test_person_key_repr_shows_no_details():
    """A PersonKey that ends up in a log or traceback must not print who it is."""
    shown = repr(PersonKey("Pat Opt", "Example", "pat@example.test", "https://example.test/pat"))
    for detail in ("Pat", "Example", "pat@", "https"):
        assert detail not in shown
