"""Email formats that public directories report."""

from __future__ import annotations

import pytest
from larkspur import FORMATS_ONE, FORMATS_TWO, FakeSearchClient, answer

from medici.discovery import find_formats

URL = "https://directory-one.example.test/larkspur"
DOMAIN = "larkspur.example.test"


def find(*sources, text=""):
    client = FakeSearchClient(answer(text, *sources))
    return find_formats("Larkspur Imaging", DOMAIN, client)


def shares(cited, title="Larkspur Imaging"):
    return [dict(r.shares) for r in find((URL, title, cited))]


def test_two_directories_that_disagree_are_both_reported():
    reports = find(FORMATS_ONE, FORMATS_TWO)
    assert [(r.source_url, dict(r.shares)) for r in reports] == [
        (FORMATS_ONE[0], {"{first}.{last}": 94.0}),
        (FORMATS_TWO[0], {"{f}.{last}": 63.0, "{first}.{last}": 36.0}),
    ]


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("[first].[last]", "{first}.{last}"),
        ("{f}{last}", "{f}{last}"),
        ("first_initial last", "{f}{last}"),
        ("[first_initial][last]", "{f}{last}"),
        ("first initial.last name", "{f}.{last}"),
        ("flast", "{f}{last}"),
        ("firstlast", "{first}{last}"),
        ("first_last", "{first}_{last}"),
        ("last.first", "{last}.{first}"),
        ("first '.' last", "{first}.{last}"),
        ("[first][l]", "{first}{l}"),
        ("{first}", "{first}"),
    ],
)
def test_ways_directories_write_a_format(written, expected):
    assert shares(f"Larkspur Imaging: {written} (71.5%)") == [{expected: 71.5}]


def test_percent_may_come_first():
    assert shares("63% f.last and 36% first.last") == [{"{f}.{last}": 63.0, "{first}.{last}": 36.0}]


@pytest.mark.parametrize(
    "cited",
    [
        "first.last is the usual format",
        "94% of addresses are right",
        "first.last or f.last, 94% of the time",
        "first.last 940%",
        "first.last 0%",
        "first.last 80%. f.last 70%",
        "first.last 80%. first.last 20%",
    ],
)
def test_anything_unclear_is_not_reported(cited):
    assert shares(cited) == []


@pytest.mark.parametrize(
    ("title", "cited"),
    [
        ("Larkspur Dental", "Larkspur Dental uses first.last (94%)"),
        ("Larkspur Imaging", "first.last (94%), e.g. jane.doe@larkspurdental.example.test"),
        ("Larkspur Imaging", "first.last (94%), e.g. jane.doe@mail.larkspur.example.test"),
    ],
)
def test_other_companies_and_domains_are_ignored(title, cited):
    assert shares(cited, title) == []


def test_the_domain_is_enough_to_identify_the_company():
    found = shares("larkspur.example.test: first.last 94%", "Directory")
    assert found == [{"{first}.{last}": 94.0}]
    assert shares("larkspur.example.test.example.test: first.last 94%", "Directory") == []


def test_the_models_own_words_are_not_evidence():
    assert find(text="Larkspur Imaging uses first.last (94%)") == []


def test_quotes_from_one_page_are_joined():
    a = (URL, "Larkspur Imaging", "f.last (63%)")
    b = (URL, "Larkspur Imaging", "first.last (36%)")
    reports = find(a, b, a)
    assert [dict(r.shares) for r in reports] == [{"{f}.{last}": 63.0, "{first}.{last}": 36.0}]


@pytest.mark.privacy
def test_no_address_from_a_directory_is_kept():
    reports = find(FORMATS_ONE)
    assert reports and "@" not in repr(reports)
    assert find(("https://directory-one.example.test/jane.doe@x", *FORMATS_ONE[1:])) == []


def test_prompt_and_limit():
    client = FakeSearchClient(answer(""))
    find_formats("Larkspur Imaging", DOMAIN, client)
    prompt, limit = client.calls[0]
    assert DOMAIN in prompt and "Larkspur Imaging" in prompt
    assert limit == 2


@pytest.mark.parametrize(
    ("company", "domain"),
    [("", DOMAIN), ("Larkspur Imaging", ""), ("Larkspur Imaging", "not a domain")],
)
def test_missing_input_means_no_search(company, domain):
    client = FakeSearchClient(answer("", FORMATS_ONE))
    assert find_formats(company, domain, client) == []
    assert client.calls == []
