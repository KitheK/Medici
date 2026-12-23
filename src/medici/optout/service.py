"""Record opt-outs and drop suppressed people from pipeline output."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass

from medici.store import contacts, suppression
from medici.store.identity import (
    PersonKey,
    canonicalize_identifier,
    lookup_digests,
    person_from_identifier,
)

__all__ = [
    "OutputPerson",
    "PersonKey",
    "canonicalize_identifier",
    "exclude_suppressed",
    "is_person_suppressed",
    "opt_out",
    "opt_out_person",
]


@dataclass(frozen=True, slots=True)
class OutputPerson:
    """A person eligible to appear in user-facing output (pre- or post-cap)."""

    name: str
    company: str
    role_label: str
    source_url: str
    excerpt: str
    identifier: str


def opt_out_person(
    conn: sqlite3.Connection, person: PersonKey, *, key: bytes | None = None
) -> None:
    """Suppress every identifier given, delete matching contacts, saved or not, for all owners,
    and remove the person from every listing, all in one transaction.

    Raises ValueError when only a name (or only a company) is given: a name alone also fits
    namesakes elsewhere, so nothing is recorded or deleted.
    """
    hkey = key if key is not None else suppression.suppression_key_from_env()
    if not _has_listings(conn):
        contacts.suppress_and_delete(conn, person, key=hkey)
        return
    from medici.listings.store import forget_person

    began = not conn.in_transaction
    if began:
        conn.execute("BEGIN IMMEDIATE")
    try:
        # The listings change sits in a savepoint; the suppression's commit makes both final.
        forget_person(conn, person)
        contacts.suppress_and_delete(conn, person, key=hkey)
    except BaseException:
        if began and conn.in_transaction:
            conn.rollback()
        raise


def _has_listings(conn: sqlite3.Connection) -> bool:
    """True when this database holds listings (the app's does; a bare contacts store may not)."""
    return (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'listing_people'"
        ).fetchone()
        is not None
    )


def is_person_suppressed(
    conn: sqlite3.Connection, person: PersonKey, *, key: bytes | None = None
) -> bool:
    """True when any identifier matches an opt-out.

    With no company, a name matches anyone of that name who opted out, because a namesake cannot
    be ruled out. Raises ValueError when there is nothing to check, rather than answering "no".
    """
    hkey = key if key is not None else suppression.suppression_key_from_env()
    digests = lookup_digests(person, hkey)
    if not digests:
        raise ValueError("nothing to check: give a name, an email or a profile URL")
    return suppression.any_suppressed(conn, digests)


def opt_out(
    conn: sqlite3.Connection,
    identifier: str,
    *,
    company: str | None = None,
    key: bytes | None = None,
) -> None:
    """Opt out by one free-form identifier; a name also needs the company."""
    opt_out_person(conn, person_from_identifier(identifier, company=company), key=key)


def exclude_suppressed(
    conn: sqlite3.Connection,
    people: Sequence[OutputPerson],
    *,
    key: bytes | None = None,
) -> list[OutputPerson]:
    """Return only people who are not on the suppression list."""
    hkey = key if key is not None else suppression.suppression_key_from_env()
    visible = []
    for person in people:
        identified = person_from_identifier(person.identifier, company=person.company)
        digests = lookup_digests(PersonKey(person.name, person.company), hkey)
        digests |= lookup_digests(identified, hkey)
        if not suppression.any_suppressed(conn, digests):
            visible.append(person)
    return visible
