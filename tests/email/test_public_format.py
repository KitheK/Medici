"""Guessing from formats that public directories report. The reports are untrusted web text."""

import dataclasses

import pytest

from medici.email import EmailGuess, NoGuess
from medici.email.public_format import (
    FormatReport,
    PublicFormatGuess,
    guess_from_reports,
    guess_with_reports,
)
from medici.fetch import Page

DOMAIN = "brightloom.example.test"
ONE = "https://formats.example.test/brightloom"
TWO = "https://directory.example.invalid/c/brightloom"
DOTTED, INITIAL = "{first}.{last}", "{f}.{last}"


def report(shares, url: str = ONE) -> FormatReport:
    return FormatReport(source_url=url, shares=shares)


def guess(name: str, *reports: FormatReport, domain: str = DOMAIN, has_mx=True):
    return guess_from_reports(name, domain, reports, mx_lookup=lambda _: has_mx)


def refused(name: str, *reports: FormatReport) -> bool:
    def mx_lookup(domain):
        raise AssertionError("looked up without a guess")

    return isinstance(guess_from_reports(name, DOMAIN, reports, mx_lookup=mx_lookup), NoGuess)


def test_two_directories_that_disagree_give_the_best_and_a_second_option():
    result = guess(
        "Tobias Wrenfield",
        report({DOTTED: 94.0}, ONE),
        report({INITIAL: 63.2, DOTTED: 35.6}, TWO),
    )
    assert result == PublicFormatGuess(
        address=f"tobias.wrenfield@{DOMAIN}",
        alternate=f"t.wrenfield@{DOMAIN}",
        sources_agree=False,
        evidence_urls=(ONE, TWO),
        has_mx=True,
        label="unverified",
    )


def test_sources_with_the_same_top_format_agree():
    result = guess(
        "Tobias Wrenfield",
        report({DOTTED: 70, INITIAL: 30}, ONE),
        report({DOTTED: 55, "{first}": 45}, TWO),
    )
    assert result.sources_agree is True
    assert result.address == f"tobias.wrenfield@{DOMAIN}"
    assert result.alternate == f"tobias@{DOMAIN}"


def test_one_format_leaves_no_second_option():
    assert guess("Tobias Wrenfield", report({DOTTED: 100})).alternate is None


def test_an_even_split_is_shown_as_disagreement():
    result = guess("Tobias Wrenfield", report({DOTTED: 100}, ONE), report({INITIAL: 100}, TWO))
    assert (result.sources_agree, result.alternate) == (False, f"t.wrenfield@{DOMAIN}")
    assert guess("Tobias Wrenfield", report({DOTTED: 50, INITIAL: 50})).sources_agree is False


@pytest.mark.parametrize(
    ("format_", "local"),
    [
        ("{first}", "tobias"),
        ("{last}", "wrenfield"),
        ("{first}{last}", "tobiaswrenfield"),
        ("{f}{last}", "twrenfield"),
        ("{first}_{l}", "tobias_w"),
        ("{last}-{first}", "wrenfield-tobias"),
        ("{f}{l}", "tw"),
        (" {First}.{LAST} ", "tobias.wrenfield"),
    ],
)
def test_reported_formats(format_, local):
    assert guess("Tobias Wrenfield", report({format_: 90})).address == f"{local}@{DOMAIN}"


@pytest.mark.parametrize("has_mx", [True, False, None])
def test_the_mx_result_is_attached(has_mx):
    assert guess("Tobias Wrenfield", report({DOTTED: 90}), has_mx=has_mx).has_mx is has_mx


def test_the_company_domain_is_looked_up_once():
    asked = []
    guess_from_reports(
        "Tobias Wrenfield", DOMAIN.upper(), [report({DOTTED: 90})], mx_lookup=asked.append
    )
    assert asked == [DOMAIN]


@pytest.mark.parametrize(
    "shares",
    [
        {},
        None,
        [DOTTED],
        {DOTTED: None},
        {DOTTED: "94%"},
        {DOTTED: True},
        {DOTTED: 0},
        {DOTTED: -5},
        {DOTTED: 101},
        {DOTTED: 10**400},
        {DOTTED: float("nan")},
        {DOTTED: float("inf")},
        {DOTTED: 80, INITIAL: 80},  # adds up to more than everyone
        {INITIAL: 940, DOTTED: 35},  # dropping only the bad share would promote the runner-up
        {INITIAL: None, DOTTED: 35},
        {DOTTED: 3},  # some format we are not told about is probably more common
        {DOTTED: 40},
        {3: 94},
    ],
)
def test_a_report_with_unusable_shares_is_ignored(shares):
    assert refused("Tobias Wrenfield", report(shares))
    result = guess("Tobias Wrenfield", report(shares, ONE), report({INITIAL: 90}, TWO))
    assert result == PublicFormatGuess(f"t.wrenfield@{DOMAIN}", None, True, (TWO,), True)


def test_shares_may_miss_a_round_hundred_by_rounding():
    assert guess("Tobias Wrenfield", report({DOTTED: 66.7, INITIAL: 33.4})).address


@pytest.mark.parametrize(
    "url",
    [
        "",
        None,
        "javascript:alert(1)",
        "file:///etc/passwd",
        "formats.example.test/x",
        "https://",
        "https://user:pw@formats.example.test/",
        "https://formats.example.test/a b",
        "https://[bad",
    ],
)
def test_a_report_without_a_web_source_is_ignored(url):
    assert refused("Tobias Wrenfield", report({DOTTED: 94}, url))


@pytest.mark.parametrize(
    "format_",
    [
        "{first.__class__}",
        "{first!r}",
        "{first:>99999999}",
        "{0}",
        "{first}{first}",
        "{middle}.{last}",
        "ceo",
        "{first}.{last}@example.invalid",
        "",
    ],
)
def test_an_unknown_format_is_never_filled_in_or_skipped_over(format_):
    """If the most common format is one we cannot write, the runner-up is not the answer."""
    assert refused("Tobias Wrenfield", report({format_: 80, DOTTED: 20}))
    result = guess("Tobias Wrenfield", report({DOTTED: 80, format_: 20}))
    assert (result.address, result.alternate) == (f"tobias.wrenfield@{DOMAIN}", None)


def test_repeating_one_source_does_not_give_it_more_weight():
    loud = [report({INITIAL: 60, DOTTED: 40}, ONE)] * 5
    result = guess("Tobias Wrenfield", *loud, report({DOTTED: 90}, TWO))
    assert result.address == f"tobias.wrenfield@{DOMAIN}"
    assert result.evidence_urls == (ONE, TWO)


def test_two_pages_of_one_site_count_as_one_source():
    pages = [report({INITIAL: 60, DOTTED: 40}, f"{ONE}/{n}") for n in range(5)]
    result = guess("Tobias Wrenfield", *pages, report({DOTTED: 90}, TWO))
    assert result.address == f"tobias.wrenfield@{DOMAIN}"


@pytest.mark.parametrize(
    "name",
    ["Tobias", "Ana de la Cruzwell", "Tobias O'Wrenfield", "Tobias Strauß", "Talent Team", ""],
)
def test_names_that_are_not_two_plain_words_are_no_guess(name):
    assert refused(name, report({DOTTED: 94}))


def test_reports_do_not_show_how_accents_or_hyphens_are_written():
    assert refused("Zoé Brontell", report({DOTTED: 94}))
    assert refused("Linnea Voss-Tarrant", report({DOTTED: 94}))
    assert refused("Anne-Wren Holtfield", report({"{f}{last}": 94}))


def test_an_accent_or_hyphen_the_address_does_not_use_does_not_matter():
    assert guess("Zoé Brontell", report({INITIAL: 94})).address == f"z.brontell@{DOMAIN}"
    assert guess("Linnea Voss-Tarrant", report({"{first}": 94})).address == f"linnea@{DOMAIN}"


def test_a_second_option_never_replaces_a_first_one_the_name_does_not_settle():
    assert refused("Zoé Brontell", report({DOTTED: 60, INITIAL: 40}))
    result = guess("Zoé Brontell", report({INITIAL: 60, DOTTED: 40}))
    assert (result.address, result.alternate) == (f"z.brontell@{DOMAIN}", None)


def test_no_reports_or_a_bad_domain_is_no_guess():
    assert refused("Tobias Wrenfield")
    assert isinstance(guess("Tobias Wrenfield", report({DOTTED: 94}), domain="nope"), NoGuess)


def test_the_label_cannot_be_changed():
    result = guess("Tobias Wrenfield", report({DOTTED: 94}))
    with pytest.raises(ValueError):
        dataclasses.replace(result, label="verified")


# Joining the two kinds of evidence.


def page(*people: tuple[str, str]) -> Page:
    text = "\n".join(f"{name}\n{local}@{DOMAIN}" for name, local in people)
    return Page(text, "http://127.0.0.1:8765/team/", 0.0)


def join(name, pages, reports):
    return guess_with_reports(name, DOMAIN, pages, reports, mx_lookup=lambda _: True)


def never():
    raise AssertionError("searched for reports that are not needed")


PUBLISHED = page(("Marisol Quenby", "marisol.quenby"), ("Ines Calderbrook", "ines.calderbrook"))


def test_company_examples_win_and_reports_are_not_even_asked_for():
    result = join("Tobias Wrenfield", [PUBLISHED], never)
    assert isinstance(result, EmailGuess)
    assert result.address == f"tobias.wrenfield@{DOMAIN}"


@pytest.mark.parametrize("pages", [[], [page(("Marisol Quenby", "marisol.quenby"))]])
def test_reports_fill_in_when_too_little_is_published(pages):
    result = join("Tobias Wrenfield", pages, lambda: [report({INITIAL: 94})])
    assert isinstance(result, PublicFormatGuess)
    assert result.address == f"t.wrenfield@{DOMAIN}"


@pytest.mark.parametrize(
    ("name", "pages"),
    [
        ("Tobias", []),  # the name cannot be parsed
        ("Zoé Brontell", [PUBLISHED]),  # format known, accents not
        ("Linnea Voss-Tarrant", [PUBLISHED]),
        (  # that address belongs to someone else
            "Magnus Quenby",
            [page(("Marisol Quenby", "mquenby"), ("Ines Calderbrook", "icalderbrook"))],
        ),
        (  # the company's own examples conflict
            "Tobias Wrenfield",
            [page(("Marisol Quenby", "marisol.quenby"), ("Ines Calderbrook", "icalderbrook"))],
        ),
    ],
)
def test_reports_never_overrule_any_other_refusal(name, pages):
    assert isinstance(join(name, pages, never), NoGuess)


def test_a_reported_format_never_gives_out_someone_elses_published_address():
    pages = [page(("Marisol Quenby", "mquenby"))]
    taken = "{f}{last}"
    assert isinstance(join("Magnus Quenby", pages, lambda: [report({taken: 94})]), NoGuess)
    result = join("Magnus Quenby", pages, lambda: [report({DOTTED: 60, taken: 40})])
    assert (result.address, result.alternate) == (f"magnus.quenby@{DOMAIN}", None)


def test_a_first_name_address_published_for_a_namesake_is_not_given_out():
    pages = [page(("Tobias Harkness", "tobias"))]
    assert isinstance(join("Tobias Wrenfield", pages, lambda: [report({"{first}": 94})]), NoGuess)
