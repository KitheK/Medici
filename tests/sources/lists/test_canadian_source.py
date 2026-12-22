from datetime import UTC, datetime

import pytest

from medici.sources.lists import SourceChanged, canadian_links, fetch_canadian
from medici.sources.lists.canadian import CANADIAN_URL

NOW = datetime(2026, 12, 21, 12, tzinfo=UTC)
BADGE = "[![Apply](https://badge.example.test/a?style=big)]"


def apply(url):
    return f"{BADGE}({url})"


def readme(*rows):
    return "\n".join(
        [
            "# Roles",
            "| Company | Role | Location | Apply | Date Posted |",
            "| Outside | Before | Toronto, ON | [x](https://no.example.test) | Dec 20, 2026 |",
            "<!-- BEGIN:INTERNSHIPS_TABLE -->",
            "",
            "| Company | Role | Location | Apply | Date Posted |",
            "|--------|------|----------|:-----:|--------------|",
            *rows,
            "<!-- END:INTERNSHIPS_TABLE -->",
            "| Outside | After | Toronto, ON | [x](https://no.example.test) | Dec 20, 2026 |",
        ]
    )


def fetch(*rows):
    return fetch_canadian(lambda url: readme(*rows), now=NOW)


def test_reads_a_row():
    asked = []

    def get_text(url):
        asked.append(url)
        link = apply("https://jobs.example.test/1")
        place = "Toronto, ON / Remote, Canada"
        return readme(f"| Maple &amp; Co | Data Intern | {place} | {link} | Dec 18, 2026 |")

    (listing,) = fetch_canadian(get_text, now=NOW)
    assert asked == [CANADIAN_URL]
    assert listing.source == "canadian"
    assert listing.company == "Maple & Co"
    assert listing.title == "Data Intern"
    assert listing.url == "https://jobs.example.test/1"
    assert listing.locations == ("Toronto, ON", "Remote, Canada")
    assert listing.posted_at == datetime(2026, 12, 18, tzinfo=UTC)
    assert listing.company_domain is None


def test_arrow_means_the_company_above_even_when_that_row_is_closed():
    rows = fetch(
        "| Maple | A | Toronto, ON | Closed🔒 | Dec 18, 2026 |",
        f"| ↳ | B | Toronto, ON | {apply('https://jobs.example.test/b')} | Dec 18, 2026 |",
        f"| ↳ | C | Toronto, ON | {apply('https://jobs.example.test/c')} | Dec 18, 2026 |",
        f"| Birch | D | Toronto, ON | {apply('https://jobs.example.test/d')} | Dec 18, 2026 |",
    )
    assert [(r.company, r.title) for r in rows] == [("Maple", "B"), ("Maple", "C"), ("Birch", "D")]


def test_an_arrow_with_no_company_above_is_dropped():
    link = apply("https://a.example.test")
    assert fetch(f"| ↳ | B | Toronto, ON | {link} | Dec 18, 2026 |") == []


def test_escaped_pipes_and_brackets_in_links_are_kept():
    link = apply("https://jobs.example.test/role_(co-op)")
    (listing,) = fetch(rf"| Maple \| Birch | A | Toronto, ON | {link} | Dec 18, 2026 |")
    assert listing.company == "Maple | Birch"
    assert listing.url == "https://jobs.example.test/role_(co-op)"


def test_an_indented_row_is_still_read():
    link = apply("https://a.example.test")
    assert len(fetch(f" | Maple | A | Toronto, ON | {link} | Dec 18, 2026 |")) == 1


def test_a_row_without_its_last_pipe_is_still_read():
    link = apply("https://a.example.test")
    assert len(fetch(f"| Maple | A | Toronto, ON | {link} | Dec 18, 2026 ")) == 1


@pytest.mark.parametrize(
    ("place", "link", "date"),
    [
        ("Toronto, ON", "Closed🔒", "Dec 18, 2026"),
        ("Toronto, ON", "[![Closed](https://b.test)](https://a.example.test)", "Dec 18, 2026"),
        ("Ontario, CA", apply("https://a.example.test"), "Dec 18, 2026"),
        ("Toronto, ON", apply("https://a.example.test"), "Dec 6, 2026"),
        ("Toronto, ON", apply("https://a.example.test"), "Dec 30, 2026"),
        ("Toronto, ON", apply("https://a.example.test"), "soon"),
        ("Toronto, ON", apply("javascript:alert(1)"), "Dec 18, 2026"),
    ],
)
def test_drops_rows_that_do_not_qualify(place, link, date):
    good = f"| Birch | Good | Toronto, ON | {apply('https://b.example.test')} | Dec 18, 2026 |"
    rows = fetch(f"| Maple | A | {place} | {link} | {date} |", good)
    assert [r.title for r in rows] == ["Good"]


def test_a_role_dated_14_days_ago_is_kept_whatever_the_hour():
    row = f"| Maple | A | Toronto, ON | {apply('https://a.example.test')} | Dec 7, 2026 |"
    assert len(fetch(row)) == 1


@pytest.mark.parametrize(
    "text",
    [
        "no markers",
        "<!-- BEGIN:INTERNSHIPS_TABLE -->\n| a |",
        "<!-- BEGIN:INTERNSHIPS_TABLE -->\n| New | Columns |\n<!-- END:INTERNSHIPS_TABLE -->",
        readme(),
        readme("| Maple | A | Toronto, ON | see site | 2026-12-18 |"),
    ],
)
def test_a_changed_page_is_an_error_not_an_empty_day(text):
    with pytest.raises(SourceChanged):
        fetch_canadian(lambda url: text, now=NOW)


def test_links_cover_old_open_rows():
    text = readme(
        f"| Maple | A | Toronto, ON | {apply('https://a.example.test/1')} | Jan 2, 2026 |",
        "| ↳ | B | Toronto, ON | Closed🔒 | Dec 18, 2026 |",
    )
    assert canadian_links(lambda url: text) == {"https://a.example.test/1": "Maple"}
