"""Collecting addresses from crawled pages."""

import time

import pytest

from medici.email.evidence import collect_addresses, normalise_domain
from medici.fetch import Page

DOMAIN = "brightloom.example.test"
TEAM = "http://127.0.0.1:8765/team/"
CAREERS = "http://127.0.0.1:8765/careers/"


def page(text: str, url: str = TEAM) -> Page:
    return Page(markdown=text, url=url, fetched_at=0.0)


def test_collects_each_address_once_with_every_page_it_was_on():
    pages = [
        page(f"Reach her at marisol.quenby@{DOMAIN}", TEAM),
        page(f"Ask Marisol.Quenby@{DOMAIN.upper()}. Or marisol.quenby@{DOMAIN}", CAREERS),
    ]
    assert collect_addresses(pages, DOMAIN) == {"marisol.quenby": (TEAM, CAREERS)}


@pytest.mark.parametrize("ending", [".", ",", ")", ">", "**", "\n", " or call", "?subject=hi"])
def test_punctuation_after_an_address_is_not_part_of_it(ending):
    found = collect_addresses([page(f"(ines.calderbrook@{DOMAIN}{ending}")], DOMAIN)
    assert list(found) == ["ines.calderbrook"]


@pytest.mark.parametrize(
    "other",
    [
        "a.person@example.invalid",
        f"a.person@mail.{DOMAIN}",
        f"a.person@{DOMAIN}.example.invalid",
        f"a.person@not-{DOMAIN}",
        f"a.person@{DOMAIN}-other",
        f"a.person [at] {DOMAIN}",
    ],
)
def test_only_the_exact_company_domain_counts(other):
    assert collect_addresses([page(other)], DOMAIN) == {}


@pytest.mark.parametrize(
    "local",
    ["jobs", "info", "hello", "Careers", "jobs.london", "hiring-team", "no-reply", "jobs2", "hr"],
)
def test_role_addresses_are_not_evidence(local):
    assert collect_addresses([page(f"Write to {local}@{DOMAIN}")], DOMAIN) == {}


def test_an_address_glued_to_other_letters_is_not_cut_down_to_a_shorter_one():
    assert collect_addresses([page(f"zoë.bront@{DOMAIN} and ë.bront@{DOMAIN}")], DOMAIN) == {}


def test_a_huge_hostile_page_is_scanned_quickly():
    text = "a" * 1_000_000 + " " + "a." * 500_000 + "@" + "b." * 500_000
    start = time.perf_counter()
    assert collect_addresses([page(text)], DOMAIN) == {}
    assert time.perf_counter() - start < 5


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" Brightloom.Example.Test. ", DOMAIN),
        ("localhost", None),
        ("", None),
        ("bad domain.example.test", None),
        ("-bad.example.test", None),
        ("a..example.test", None),
        ("192.0.2.1", None),
        ("http://brightloom.example.test", None),
        ("x" * 64 + ".example.test", None),
        (".".join(["abcdefgh"] * 40), None),
        ("brïghtloom.example.test", None),
    ],
)
def test_normalise_domain(raw, expected):
    assert normalise_domain(raw) == expected
