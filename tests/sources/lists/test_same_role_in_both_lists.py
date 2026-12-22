import json
from datetime import UTC, datetime

import pytest

from medici.listings.models import listing_key
from medici.sources.lists import fetch_canadian, fetch_simplify

NOW = datetime(2026, 12, 21, 12, tzinfo=UTC)
LEVER = "https://jobs.lever.co/maple-invented/00000000-0000-4000-8000-000000000001"
ASHBY = "https://jobs.ashbyhq.com/maple-invented/00000000-0000-4000-8000-000000000002"


@pytest.mark.parametrize(
    ("in_simplify", "in_canadian"),
    [
        ("https://jobs.example.test/1?utm_source=Simplify", "https://jobs.example.test/1/"),
        (f"{LEVER}/apply", f"{LEVER}/"),
        (f"{ASHBY}/application?embed=true", f"{ASHBY}/"),
    ],
)
def test_the_same_role_has_one_listing_key(in_simplify, in_canadian):
    row = {
        "company_name": "Maple",
        "title": "Intern",
        "url": in_simplify,
        "locations": ["Toronto, ON, Canada"],
        "date_posted": int(NOW.timestamp()),
        "active": True,
        "is_visible": True,
    }
    text = "\n".join(
        [
            "<!-- BEGIN:INTERNSHIPS_TABLE -->",
            "| Company | Role | Location | Apply | Date Posted |",
            "|---|---|---|---|---|",
            f"| Maple | Intern | Toronto, ON | [![A](https://b.test)]({in_canadian}) "
            "| Dec 21, 2026 |",
            "<!-- END:INTERNSHIPS_TABLE -->",
        ]
    )
    (one,) = fetch_simplify(lambda url: json.dumps([row]), now=NOW)
    (two,) = fetch_canadian(lambda url: text, now=NOW)
    assert listing_key(one.url) == listing_key(two.url)


def test_different_roles_on_one_page_stay_different():
    keys = {listing_key(f"https://jobs.example.test/search?gh_jid={n}") for n in (1, 2)}
    assert len(keys) == 2
