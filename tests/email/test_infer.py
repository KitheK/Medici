"""Inferring an address format from published examples, or refusing to."""

import random
import string
import time
from pathlib import Path

import pytest

from medici.email.infer import InferredAddress, NoGuess, infer_address
from medici.fetch import Page
from medici.fetch.html import html_to_markdown

DOMAIN = "brightloom.example.test"
URL = "http://127.0.0.1:8765/team/"
SITE = Path(__file__).resolve().parents[2] / "fixtures" / "site"


def team(*people: tuple[str, str], url: str = URL) -> Page:
    """A page listing (name, local part) pairs the way the fixture team page does."""
    text = "\n\n".join(f"## {name}\n\nContact: {local}@{DOMAIN}" for name, local in people)
    return Page(markdown=text, url=url, fetched_at=0.0)


def infer(name: str, *pages: Page, domain: str = DOMAIN):
    return infer_address(name, domain, pages)


def address(name: str, *pages: Page) -> str | None:
    result = infer(name, *pages)
    return result.address if isinstance(result, InferredAddress) else None


DOTTED = team(("Marisol Quenby", "marisol.quenby"), ("Ines Calderbrook", "ines.calderbrook"))


def test_fixture_site_gives_a_guess_with_its_sources():
    pages = [
        Page(html_to_markdown((SITE / p / "index.html").read_text(encoding="utf-8")), u, 0.0)
        for p, u in [("about", "http://f/about/"), ("team", URL), ("careers", "http://f/careers/")]
    ]
    assert infer("Tobias Wrenfield", *pages) == InferredAddress(
        address=f"tobias.wrenfield@{DOMAIN}", evidence_urls=(URL, "http://f/careers/")
    )


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ("marisol.quenby", "ines.calderbrook", "tobias.wrenfield"),
        ("marisol_quenby", "ines_calderbrook", "tobias_wrenfield"),
        ("marisol-quenby", "ines-calderbrook", "tobias-wrenfield"),
        ("marisolquenby", "inescalderbrook", "tobiaswrenfield"),
        ("quenby.marisol", "calderbrook.ines", "wrenfield.tobias"),
        ("mquenby", "icalderbrook", "twrenfield"),
        ("m.quenby", "i.calderbrook", "t.wrenfield"),
        ("marisolq", "inesc", "tobiasw"),
        ("quenbym", "calderbrooki", "wrenfieldt"),
    ],
)
def test_each_supported_format(first, second, expected):
    pages = team(("Marisol Quenby", first), ("Ines Calderbrook", second))
    assert address("Tobias Wrenfield", pages) == f"{expected}@{DOMAIN}"


def test_no_published_address_is_no_guess():
    assert isinstance(infer("Tobias Wrenfield"), NoGuess)


def test_one_example_is_no_guess():
    pages = team(("Marisol Quenby", "marisol.quenby"))
    assert isinstance(infer("Tobias Wrenfield", pages), NoGuess)


def test_the_same_address_on_two_pages_is_still_one_example():
    person = ("Marisol Quenby", "marisol.quenby")
    pages = [team(person), team(person, url="http://f/careers/")]
    assert isinstance(infer("Tobias Wrenfield", *pages), NoGuess)


def test_role_addresses_do_not_make_up_the_second_example():
    pages = team(("Marisol Quenby", "marisol.quenby"), ("Jobs", "jobs"), ("Info Desk", "info.desk"))
    assert isinstance(infer("Tobias Wrenfield", pages), NoGuess)


def test_department_addresses_do_not_look_like_people():
    pages = team(("People Ops", "peopleops"), ("Talent Team", "talentteam"))
    assert isinstance(infer("Tobias Wrenfield", pages), NoGuess)


def test_an_address_without_a_matching_name_on_the_pages_is_not_an_example():
    """Without the name, first.last and last.first cannot be told apart."""
    pages = Page(f"Write to marisol.quenby@{DOMAIN} or ines.calderbrook@{DOMAIN}", URL, 0.0)
    assert isinstance(infer("Tobias Wrenfield", pages), NoGuess)


def test_the_name_may_be_on_another_crawled_page():
    names = Page("## Marisol Quenby\n\n## Ines Calderbrook", "http://f/about/", 0.0)
    mail = Page(f"marisol.quenby@{DOMAIN} ines.calderbrook@{DOMAIN}", URL, 0.0)
    assert infer("Tobias Wrenfield", names, mail).evidence_urls == (URL,)


def test_bare_first_names_are_not_enough():
    """`fleet@` and `marisol@` have the same shape, so a single word proves nothing."""
    pages = team(("Marisol Quenby", "marisol"), ("Fleet Software", "fleet"))
    assert isinstance(infer("Tobias Wrenfield", pages), NoGuess)


def test_conflicting_examples_are_no_guess_even_with_a_majority():
    pages = team(
        ("Marisol Quenby", "marisol.quenby"),
        ("Ines Calderbrook", "ines.calderbrook"),
        ("Dov Harkness", "dharkness"),
    )
    result = infer("Tobias Wrenfield", pages)
    assert isinstance(result, NoGuess)
    assert "different formats" in result.reason


def test_an_example_that_fits_two_formats_is_not_counted():
    pages = Page(
        f"Marisol Quenby\nQuenby Marisol\nmarisol.quenby@{DOMAIN}\n"
        f"Ines Calderbrook\nines.calderbrook@{DOMAIN}",
        URL,
        0.0,
    )
    assert isinstance(infer("Tobias Wrenfield", pages), NoGuess)


def test_words_on_separate_lines_are_not_joined_into_a_name():
    pages = Page(
        f"## Marisol\nQuenby\nmarisol.quenby@{DOMAIN}\n\n"
        f"## Ines\nCalderbrook\nines.calderbrook@{DOMAIN}",
        URL,
        0.0,
    )
    assert isinstance(infer("Tobias Wrenfield", pages), NoGuess)


@pytest.mark.parametrize(
    "name",
    [
        "",
        "   ",
        "Tobias",
        "Ana de la Cruzwell",
        "Tobias K. Wrenfield",
        "Wrenfield, Tobias",
        "T Wrenfield",
        "Tobias W.",
        "Tobias O'Wrenfield",
        "Tobias Wrenfield2",
        "Тобиас Wrenfield",
        "Tobias Strauß",
        "Tobias Müllwren",
        "Talent Team",
        "a@b wren",
        "Tobias " + "w" * 70,
    ],
)
def test_names_the_format_cannot_settle_are_no_guess(name):
    assert isinstance(infer(name, DOTTED), NoGuess)


def test_extra_spaces_and_case_in_the_name_do_not_matter():
    assert address("  tobias \n WRENFIELD ", DOTTED) == f"tobias.wrenfield@{DOMAIN}"


def test_accented_name_is_no_guess_until_the_company_shows_how_it_writes_accents():
    assert isinstance(infer("Zoé Brontell", DOTTED), NoGuess)


def test_accented_name_follows_two_published_accented_examples():
    pages = team(("René Quenby", "rene.quenby"), ("Inés Calderbrook", "ines.calderbrook"))
    assert address("Zoé Brontell", pages) == f"zoe.brontell@{DOMAIN}"


def test_one_accented_example_is_not_enough_for_an_accented_name():
    pages = team(("Marisol Quenby", "marisol.quenby"), ("Inés Calderbrook", "ines.calderbrook"))
    assert isinstance(infer("Zoé Brontell", pages), NoGuess)
    assert address("Tobias Wrenfield", pages) == f"tobias.wrenfield@{DOMAIN}"


def test_decomposed_accents_are_read_like_composed_ones():
    pages = team(("Rene\u0301 Quenby", "rene.quenby"), ("Ine\u0301s Calder", "ines.calder"))
    assert address("Zoe\u0301 Brontell", pages) == f"zoe.brontell@{DOMAIN}"


def test_an_accent_the_address_does_not_use_does_not_matter():
    pages = team(("Marisol Quenby", "marisolq"), ("Ines Calderbrook", "inesc"))
    assert address("Tobias Wrénfield", pages) == f"tobiasw@{DOMAIN}"


def test_hyphenated_name_is_no_guess_until_the_company_shows_how_it_writes_hyphens():
    assert isinstance(infer("Linnea Voss-Tarrant", DOTTED), NoGuess)


@pytest.mark.parametrize(
    ("one", "two", "expected"),
    [
        ("hollis.brandt-maple", "orrin.dacosta-finch", "linnea.voss-tarrant"),
        ("hollis.brandtmaple", "orrin.dacostafinch", "linnea.vosstarrant"),
    ],
)
def test_hyphenated_name_follows_two_published_hyphenated_examples(one, two, expected):
    pages = team(("Hollis Brandt-Maple", one), ("Orrin Dacosta-Finch", two))
    assert address("Linnea Voss-Tarrant", pages) == f"{expected}@{DOMAIN}"


def test_conflicting_hyphen_examples_only_block_hyphenated_names():
    pages = team(
        ("Hollis Brandt-Maple", "hollis.brandt-maple"),
        ("Orrin Dacosta-Finch", "orrin.dacostafinch"),
        ("Ada Wren-Holt", "ada.wren-holt"),
    )
    assert isinstance(infer("Linnea Voss-Tarrant", pages), NoGuess)
    assert address("Tobias Wrenfield", pages) == f"tobias.wrenfield@{DOMAIN}"


def test_a_hyphenated_first_name_is_not_cut_to_one_initial():
    pages = team(("Hollis Brandt-Maple", "hbrandt-maple"), ("Orrin Da-Finch", "oda-finch"))
    assert address("Linnea Voss-Tarrant", pages) == f"lvoss-tarrant@{DOMAIN}"
    assert isinstance(infer("Anne-Wren Holtfield", pages), NoGuess)


def test_an_address_published_for_someone_else_is_never_guessed():
    pages = team(("Marisol Quenby", "mquenby"), ("Ines Calderbrook", "icalderbrook"))
    assert isinstance(infer("Magnus Quenby", pages), NoGuess)
    assert address("Marisol Quenby", pages) == f"mquenby@{DOMAIN}"


def test_a_published_address_with_no_name_beside_it_may_still_be_guessed():
    extra = Page(f"Press photos: tobias.wrenfield@{DOMAIN}", "http://f/press/", 0.0)
    assert address("Tobias Wrenfield", DOTTED, extra) == f"tobias.wrenfield@{DOMAIN}"


def test_typing_a_name_without_its_accent_still_means_the_same_person():
    pages = team(("Marisol Quenby", "marisol.quenby"), ("Inés Calderbrook", "ines.calderbrook"))
    assert address("Ines Calderbrook", pages) == f"ines.calderbrook@{DOMAIN}"


def test_a_bad_domain_is_no_guess():
    assert isinstance(infer("Tobias Wrenfield", DOTTED, domain="not a domain"), NoGuess)


def test_reasons_never_repeat_the_name_or_an_address():
    for pages in ([], [DOTTED], [team(("Marisol Quenby", "marisol.quenby"))]):
        reason = infer("Tobias O'Wrenfield", *pages).reason
        assert "Wrenfield" not in reason and "@" not in reason


def test_a_huge_page_of_capitalised_words_is_handled_quickly():
    rng = random.Random(1)
    words = ["".join(rng.choices(string.ascii_lowercase, k=6)).title() for _ in range(300_000)]
    start = time.perf_counter()
    assert address("Tobias Wrenfield", DOTTED, Page(" ".join(words), "http://f/blog/", 0.0))
    assert time.perf_counter() - start < 30
