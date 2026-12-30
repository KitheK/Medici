"""Which web address may stand for a company, worked out without asking anyone (E15-11)."""

from __future__ import annotations

import pytest

from medici.logos.domains import Site, same_company, site_of, sites_for


@pytest.mark.parametrize(
    ("given", "site"),
    [
        ("oakmoss.example", "oakmoss.example"),
        ("https://www.Oakmoss.example/careers?x=1", "oakmoss.example"),
        ("careers.oakmoss.example", "oakmoss.example"),
        ("jobs.eu.oakmoss.co.uk", "oakmoss.co.uk"),
        ("https://jobs.oakmoss.gc.ca:443/1", "oakmoss.gc.ca"),
        ("OAKMOSS.example.", "oakmoss.example"),
        # Not a company's address.
        ("", None),
        ("oakmoss", None),
        ("127.0.0.1", None),
        ("http://[::1]/", None),
        ("router.local", None),
        ("not a domain", None),
        ("https://user@", None),
        (None, None),
        ("linkedin.com", None),
        # Hiring sites host many companies.
        ("https://oakmoss.wd3.myworkdayjobs.com/en-US/jobs/1", None),
        ("https://boards.greenhouse.io/oakmoss/jobs/1", None),
        ("jobs.lever.co", None),
        ("https://oakmoss.bamboohr.com/careers/2", None),
        ("workday.com", None),
        ("https://apply.workable.com/oakmoss", None),
    ],
)
def test_an_address_becomes_the_companys_own_or_nothing(given, site):
    assert site_of(given) == site


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ("Oakmoss Labs Inc.", "OAKMOSS LABS", True),
        ("Oakmoss & Sons", "Oakmoss and Sons", True),
        ("Oakmoss Canada", "Oakmoss", True),
        ("Oakmoss", "Oakmoss Labs", False),
        ("Canada", "Oakmoss", False),
        ("", "", False),
    ],
)
def test_names_agree_apart_from_small_things(one, other, same):
    assert same_company(one, other) is same


def test_an_address_the_user_gave_comes_first_and_is_trusted():
    found = sites_for("Oakmoss Labs", "https://boards.greenhouse.io/oakmoss/1", "oakmoss.example")
    assert found[0] == Site("oakmoss.example", trusted=True)


def test_a_link_to_a_site_named_after_the_company_is_trusted():
    for company in ("Oakmoss", "Oakmoss Canada", "Oakmoss Labs"):
        assert sites_for(company, "https://careers.oakmoss.example/1", None)[0] == Site(
            "oakmoss.example", trusted=True
        )


def test_a_link_to_any_other_site_must_be_checked():
    """It may be a hiring site that is not in the list."""
    assert sites_for("Oakmoss", "https://oakmoss.hiretool.example/1", None)[0] == Site(
        "hiretool.example", trusted=False
    )


def test_with_only_a_hiring_site_two_addresses_are_guessed_and_must_be_checked():
    assert sites_for("Oakmoss Labs Inc.", "https://jobs.lever.co/oakmoss/1", None) == [
        Site("oakmosslabs.com", trusted=False),
        Site("oakmosslabs.ca", trusted=False),
    ]


@pytest.mark.parametrize("company", ["", "&", "X", "木の会社", "a" * 80])
def test_a_name_that_makes_no_address_is_not_guessed(company):
    assert sites_for(company, "https://jobs.lever.co/x/1", None) == []


def test_no_address_is_given_twice():
    found = sites_for("Oakmoss", "https://oakmoss.com/1", "www.oakmoss.com")
    assert [site.domain for site in found] == ["oakmoss.com", "oakmoss.ca"]


def test_a_country_that_is_part_of_the_name_is_kept():
    """Else "Royal Bank of Canada" would lead to royalbankof.com."""
    assert [site.domain for site in sites_for("Union of Canada", None, None)] == [
        "unionofcanada.com",
        "unionofcanada.ca",
    ]
