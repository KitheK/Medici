import json
from datetime import UTC, datetime, timedelta

import pytest

from medici.sources.lists import SourceChanged, fetch_simplify, simplify_links
from medici.sources.lists.simplify import SIMPLIFY_URL

NOW = datetime(2026, 12, 21, 12, tzinfo=UTC)


def row(**changes):
    base = {
        "company_name": "Maple Robotics",
        "title": "Software Intern",
        "url": "https://jobs.example.test/1",
        "company_url": "https://simplify.example.test/c/Maple",
        "locations": ["Toronto, ON, Canada"],
        "date_posted": int((NOW - timedelta(days=2)).timestamp()),
        "active": True,
        "is_visible": True,
    }
    return base | changes


def fetch(*rows):
    return fetch_simplify(lambda url: json.dumps(rows), now=NOW)


def test_reads_the_facts_and_nothing_else():
    asked = []

    def get_text(url):
        asked.append(url)
        return json.dumps([row()])

    (listing,) = fetch_simplify(get_text, now=NOW)
    assert asked == [SIMPLIFY_URL]
    assert listing.source == "simplify"
    assert listing.company == "Maple Robotics"
    assert listing.title == "Software Intern"
    assert listing.url == "https://jobs.example.test/1"
    assert listing.locations == ("Toronto, ON, Canada",)
    assert listing.posted_at == NOW - timedelta(days=2)
    assert listing.company_domain is None
    assert listing.description is None


@pytest.mark.parametrize(
    "changes",
    [
        {"active": False},
        {"is_visible": False},
        {"locations": ["Ontario, CA"]},
        {"locations": ["San Jose, CA", "Remote in USA"]},
        {"date_posted": int((NOW - timedelta(days=14, seconds=1)).timestamp())},
        {"date_posted": int((NOW + timedelta(days=3)).timestamp())},
        {"date_posted": None},
        {"date_posted": 10**30},
        {"url": "javascript:alert(1)"},
        {"url": "https://[broken"},
        {"company_name": " "},
        {"title": None},
        {"locations": None},
    ],
)
def test_drops_a_row_and_keeps_the_rest(changes):
    good = row(url="https://jobs.example.test/good")
    assert [r.url for r in fetch(row(**changes), good, "not a row")] == [good["url"]]


def test_keeps_a_role_posted_exactly_14_days_ago():
    assert len(fetch(row(date_posted=int((NOW - timedelta(days=14)).timestamp())))) == 1


def test_one_canadian_location_among_others_is_enough():
    assert len(fetch(row(locations=["San Jose, CA", "Remote in Canada"]))) == 1


@pytest.mark.parametrize("text", ["{}", "<html>", "[]", '[{"other": 1}]'])
def test_an_unreadable_file_is_an_error_not_an_empty_day(text):
    with pytest.raises(SourceChanged):
        fetch_simplify(lambda url: text, now=NOW)


def test_links_cover_every_country_open_or_closed_for_400_days():
    def posted(days):
        return int((NOW - timedelta(days=days)).timestamp())

    rows = [
        row(url="https://jobs.example.test/us", locations=["Austin, TX"], date_posted=posted(399)),
        row(url="https://jobs.example.test/closed", active=False, company_name="Birch"),
        row(url="https://jobs.example.test/too-old", date_posted=posted(401)),
        row(url="https://jobs.example.test/no-date", date_posted=None),
        row(url="javascript:alert(1)"),
        "not a row",
    ]
    assert simplify_links(lambda url: json.dumps(rows), now=NOW) == {
        "https://jobs.example.test/us": "Maple Robotics",
        "https://jobs.example.test/closed": "Birch",
    }


def test_links_from_an_unreadable_file_are_an_error():
    with pytest.raises(SourceChanged):
        simplify_links(lambda url: "[]", now=NOW)
