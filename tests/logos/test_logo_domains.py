"""Which web address may stand for a company, worked out without asking anyone (E15-11)."""

from __future__ import annotations

import pytest

from medici.logos.domains import KNOWN, Site, names, same_company, site_of, sites_for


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


def test_an_address_read_from_a_posting_comes_first_and_is_trusted_only_by_its_name():
    """A model copies it out of untrusted text, so it may be anybody's."""
    link = "https://x.wd3.myworkdayjobs.com/1"
    assert sites_for("Oakmoss", link, "oakmoss.example")[0] == Site("oakmoss.example", True)
    assert sites_for("Oakmoss", link, "hiretool.example")[0] == Site("hiretool.example", False)


def test_a_link_to_a_site_named_after_the_company_is_trusted():
    for company in ("Oakmoss", "Oakmoss Canada", "Oakmoss Group"):
        assert sites_for(company, "https://careers.oakmoss.example/1", None)[0] == Site(
            "oakmoss.example", trusted=True
        )


def test_a_link_to_any_other_site_must_be_checked():
    """It may be a hiring site that is not in the list."""
    assert sites_for("Oakmoss", "https://oakmoss.hiretool.example/1", None)[0] == Site(
        "hiretool.example", trusted=False
    )


def test_with_only_a_hiring_site_two_addresses_are_guessed_and_must_be_checked():
    assert sites_for("Oakmoss Labs Inc.", "https://x.wd3.myworkdayjobs.com/oakmoss/1", None) == [
        Site("oakmosslabs.com", trusted=False, guessed=True),
        Site("oakmosslabs.ca", trusted=False, guessed=True),
    ]


@pytest.mark.parametrize("company", ["", "&", "X", "木の会社", "a" * 80])
def test_a_name_that_makes_no_address_is_not_guessed(company):
    assert sites_for(company, "https://x.wd3.myworkdayjobs.com/1", None) == []


def test_a_site_named_after_only_a_part_of_the_name_is_checked_first():
    """Else "General Oakmoss" would show the logo of general.com."""
    link = "https://careers.general.example/1"
    assert sites_for("General Oakmoss", link, None)[0] == Site("general.example", trusted=False)


def test_no_address_is_given_twice():
    found = sites_for("Oakmoss", "https://oakmoss.com/1", "www.oakmoss.com")
    assert [site.domain for site in found] == ["oakmoss.com", "oakmoss.ca"]


def test_a_country_that_is_part_of_the_name_is_kept():
    """Else "Royal Bank of Canada" would lead to royalbankof.com."""
    assert [site.domain for site in sites_for("Union of Canada", None, None)] == [
        "unionofcanada.com",
        "unionofcanada.ca",
    ]


@pytest.mark.parametrize(
    ("company", "domain"),
    [
        ("Bank of Montreal", "bmo.com"),
        ("BANK OF MONTREAL Inc.", "bmo.com"),
        ("Royal Bank of Canada", "rbc.com"),
        ("Canadian National Railway", "cn.ca"),
    ],
)
def test_a_well_known_company_whose_address_cannot_be_guessed(company, domain):
    assert sites_for(company, "https://x.wd3.myworkdayjobs.com/1", None)[0] == Site(domain, True)
    # It stays trusted when the posting names it too.
    assert sites_for(company, None, domain)[0] == Site(domain, True)


def test_the_well_known_list_is_tidy():
    for company, domain in KNOWN.items():
        assert site_of(domain) == domain
        assert sites_for(company, None, None)[0].domain == domain


def test_a_name_that_only_starts_like_a_well_known_one_is_another_company():
    assert "bmo.com" not in [s.domain for s in sites_for("Bank of Montreal Lake", None, None)]


def test_a_page_may_add_or_leave_out_a_word_such_as_technologies():
    assert same_company("Oakmoss", "Oakmoss Technology, Inc.")
    assert same_company("Oakmoss Group", "Oakmoss")
    assert not same_company("Oakmoss", "Oakmoss Bakery")
    assert not same_company("Technology", "Group")
    # The address is still made from the whole name.
    assert sites_for("Oakmoss Group", None, None)[0].domain == "oakmossgroup.com"


@pytest.mark.parametrize("word", ["Air", "Health", "Statistics"])
def test_canada_is_kept_where_the_rest_would_be_another_name(word):
    assert sites_for(f"{word} Canada", None, None)[0].domain == f"{word.lower()}canada.com"
    assert not same_company(f"{word} Canada", word)


@pytest.mark.privacy
@pytest.mark.parametrize(
    "company", ["LinkedIn", "Licdn", "Linkedin Canada", "Workday", "Gusto", "Indeed"]
)
def test_a_guess_never_leads_to_a_site_medici_does_not_read(company):
    assert not [s for s in sites_for(company, None, None) if site_of(s.domain) != s.domain]
    assert "linkedin.com" not in [s.domain for s in sites_for(company, None, None)]


def text_sites(company: str, text: str) -> list[Site]:
    guesses = {site.domain for site in sites_for(company, None, None)}
    return [s for s in sites_for(company, None, None, text) if s.domain not in guesses]


@pytest.mark.parametrize(
    ("company", "text"),
    [
        ("Oakmoss", "Write to https://oakmoss.example."),
        ("Oakmoss", "See https://www.oakmoss.dev/privacy for more"),
        ("Oakmoss Labs", "Email https://oakmosslabs.example"),
        ("Oakmoss AI", "We are at https://oakmoss.ai"),
    ],
)
def test_an_address_in_the_description_that_carries_the_name_is_trusted(company, text):
    (site,) = text_sites(company, text)
    assert site.trusted and site.domain.startswith("oakmoss")


def test_an_email_address_names_a_site_too():
    (first, *_guesses) = sites_for("Example", None, None, "Write to careers@mail.example.com.")
    assert first == Site("example.com", trusted=True)


def test_other_addresses_in_the_description_are_checked_first():
    """A real posting for one company named the site of another."""
    text = "Checked by https://otherfirm.example. Benefits: https://helper.example, https://helper.example"
    assert text_sites("Oakmoss", text) == [
        Site("helper.example", trusted=False),
        Site("otherfirm.example", trusted=False),
    ]


def test_social_hiring_and_broken_addresses_in_a_description_are_left():
    text = (
        "https://www.linkedin.com/x https://x.com/a https://jobs.lever.co/a https://www.gmail.com/"
        " https://notion.site/z We ship rockets.com.This is fun. www.youtube.com/oakmoss"
        " https://forms.google.com/1 https://127.0.0.1/ https://media.licdn.com/x"
        " https://bsky.app/a https://t.co/b https://www.fb.com/c https://threads.com/d"
    )
    assert text_sites("Oakmoss", text) == []


def test_only_a_few_addresses_of_a_description_are_tried():
    assert len(text_sites("Oakmoss", " ".join(f"https://site{n}.example" for n in range(50)))) == 3


def test_the_board_comes_before_even_the_short_list():
    (first, second, *_rest) = sites_for("TD", "https://jobs.lever.co/td-roofing/1", None)
    assert (first.board, second.domain) == (True, "td.com")


def test_the_board_comes_before_the_guesses():
    found = sites_for("Oakmoss", "https://jobs.lever.co/oakmoss/1", None, "https://helper.example")
    assert [site.domain for site in found] == [
        "https://jobs.lever.co/oakmoss",
        "helper.example",
        "oakmoss.com",
        "oakmoss.ca",
    ]
    assert found[0].board and [site.guessed for site in found] == [False, False, True, True]


@pytest.mark.parametrize("name", ["BMO", "RBC", "TD Bank", "TD", "University of Waterloo", "EY"])
def test_the_short_list_knows_common_short_names(name):
    assert sites_for(name, None, None)[0].trusted


@pytest.mark.parametrize(
    ("company", "domain", "said", "same"),
    [
        ("Royal Oak Books", "rob.example", "ROB", True),
        ("Royal Oak Books of Canada", "rob.example", "R.O.B.", True),
        ("Royal Oak Books", "other.example", "ROB", False),  # the address is not the initials
        ("Royal Oak", "ro.example", "RO", False),  # two letters are too few
        ("Oakmoss", "helper.example", "Oakmoss Inc.", True),
    ],
)
def test_initials_count_only_when_the_address_is_those_initials(company, domain, said, same):
    assert names(company, Site(domain, False), said) is same
    assert not names("Royal Oak Books", Site("rob.example", False, guessed=True), "ROB")
