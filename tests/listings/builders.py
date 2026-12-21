"""Invented rows for listing tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from medici.listings.models import ListingPerson, RawListing
from medici.listings.store import add_listings, list_live

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
DAY = timedelta(days=1)


def raw(number=1, **changes):
    values = {
        "source": "simplify",
        "company": "Example Robotics",
        "title": "Software Intern",
        "url": f"https://jobs.example.test/robotics/{number}",
        "locations": ("Toronto, ON",),
        "posted_at": NOW - DAY,
    }
    return RawListing(**(values | changes))


def person(name="Pat Opt", **changes):
    first, last = name.lower().split()
    values = {
        "id": None,
        "name": name,
        "role_text": "Engineer",
        "label": "team",
        "confidence": "medium",
        "source_url": "https://robotics.example.test/team",
        "excerpt": f"{name}, Engineer",
        "company_confirmed": True,
        "email": f"{first}.{last}@example.test",
        "email_alternate": f"{first[0]}{last}@example.test",
        "email_sources": ("https://formats.example.test/robotics",),
        "no_guess_reason": None,
    }
    return ListingPerson(**(values | changes))


def add_one(conn, number=1, *, now=NOW, **changes):
    """Add one listing and return its id."""
    row = raw(number, **changes)
    assert add_listings(conn, [row], now=now).added == 1
    return next(item.id for item in list_live(conn, now=now) if item.raw.url == row.url)


def table_text(conn):
    """Everything stored in every table, to prove that something is gone."""
    names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    return "\n".join(str(tuple(row)) for n in names for row in conn.execute(f"SELECT * FROM {n}"))
