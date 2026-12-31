"""The company's own website, for a listed job that came without one.

Research reads that site for people, and an email guess needs its address. It is looked for only
when someone asks Medici to find people, and is then saved with the listing. The rules are those of
the logos (``medici.logos``), but stricter: an address made from the company's name alone never
counts. It may be a namesake's, and a wrong address here means a stranger, not a wrong picture.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from functools import cache

from medici.listings import store
from medici.listings.models import Listing, RawListing
from medici.logos.domains import sites_for
from medici.logos.folder import clean_name
from medici.logos.source import Sites


@cache
def _sites() -> Sites:
    """One for the program, so that what each site's robots.txt says is read once."""
    return Sites()


def find_website(raw: RawListing) -> str | None:
    """The company's domain, or None when nothing shows which it is."""
    company = clean_name(raw.company)
    try:
        return _sites().website(company, sites_for(company, raw.url, None, raw.description))
    except Exception:  # noqa: BLE001 - its message could quote a page; web search may still help
        return None


def with_website(conn: sqlite3.Connection, listing: Listing, *, now: datetime) -> Listing:
    """The listing with its company's website, looked for now if there is none, and saved."""
    if listing.raw.company_domain:
        return listing
    domain = find_website(listing.raw)
    if domain is None:
        return listing
    store.save_website(conn, listing.id, domain)
    return store.get_listing(conn, listing.id, now=now) or listing
