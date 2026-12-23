"""Re-verify a user's saved contacts, mark the ones whose page is gone stale, delete at 180 days.

A re-check fetches each saved entry's source page again. When the page still carries the exact
excerpt naming the person, the entry is verified: ``last_verified_at`` moves to now and the entry
lives another 180 days. When the page is gone, or no longer names the person, nothing is written:
the entry keeps its old ``last_verified_at``, so it shows as stale and ages out on its own.

Stale needs no column of its own. It means "not verified within one re-check interval"
(``REVERIFY_EVERY``): a check that finds the page renews the entry, so only an entry the last
check could not confirm is older than that. Entries 180 days past their last verification are
deleted before any page is fetched, so a page that comes back cannot revive one.

Every query is scoped by the user's id, and only saved entries are touched; unsaved results keep
their own 30-day expiry.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.error import HTTPError

from medici.contacts.validator import is_valid_contact
from medici.fetch.allowlist import NotAllowed
from medici.fetch.fetcher import Page, ResponseTooLarge, Skipped, TooManyRedirects
from medici.network.save import list_saved
from medici.store.contacts import SAVED_RETENTION_DAYS, StoredContact, expires_at_for
from medici.store.db import transaction

REVERIFY_EVERY = timedelta(days=7)
SAVED_LIFETIME = timedelta(days=SAVED_RETENTION_DAYS)

# A page that answers with one of these is gone; any other failure only means it could not be read.
GONE_STATUSES = frozenset({404, 410})
# OSError covers URLError (and so HTTPError), timeouts and refused connections.
_UNREADABLE = (OSError, NotAllowed, ResponseTooLarge, TooManyRedirects)

Read = Page | Literal["gone", "unreachable"]


@dataclass(frozen=True, slots=True)
class ReverifyReport:
    """What one re-check of a user's saved contacts found. Ids are in saving order."""

    checked_at: datetime
    verified: tuple[int, ...]
    gone: tuple[int, ...]
    unreachable: tuple[int, ...]
    deleted: int


def is_stale(contact: StoredContact, *, now: datetime) -> bool:
    """True when the entry has not been verified within one re-check interval."""
    return now - contact.last_verified_at >= REVERIFY_EVERY


def reverify_saved(
    conn: sqlite3.Connection, fetcher, *, owner_id: str, now: datetime
) -> ReverifyReport:
    """Delete the user's entries 180 days past verification, then re-check the rest.

    ``fetcher`` is a ``medici.fetch.Fetcher`` (anything with its ``get``). Each source page is
    fetched once a run, whatever the number of entries saved from it.
    """
    if not isinstance(owner_id, str) or not owner_id.strip():
        raise ValueError("a re-check needs the user's id")
    if not isinstance(now, datetime) or now.tzinfo is None:
        raise ValueError("now must be a time with its zone")
    deleted = _delete_unverified(conn, owner_id=owner_id, now=now)
    pages: dict[str, Read] = {}
    verified: list[int] = []
    gone: list[int] = []
    unreachable: list[int] = []
    for contact in list_saved(conn, owner_id=owner_id, now=now):
        if contact.source_url not in pages:
            pages[contact.source_url] = _read(fetcher, contact.source_url)
        page = pages[contact.source_url]
        if page == "unreachable":
            unreachable.append(contact.id)
        elif page != "gone" and is_valid_contact(contact.name, contact.excerpt, page.markdown):
            verified.append(contact.id)
        else:
            gone.append(contact.id)
    _renew(conn, owner_id=owner_id, contact_ids=verified, now=now)
    return ReverifyReport(
        checked_at=now,
        verified=tuple(verified),
        gone=tuple(gone),
        unreachable=tuple(unreachable),
        deleted=deleted,
    )


def _read(fetcher, url: str) -> Read:
    """The page, "gone" when the site says it is, or "unreachable" when it could not be read."""
    try:
        result = fetcher.get(url)
    except HTTPError as err:
        return "gone" if err.code in GONE_STATUSES else "unreachable"
    except _UNREADABLE:
        return "unreachable"
    if isinstance(result, Skipped):
        return "unreachable"
    return result


def _delete_unverified(conn: sqlite3.Connection, *, owner_id: str, now: datetime) -> int:
    with transaction(conn):
        rows = conn.execute(
            "SELECT id, last_verified_at FROM contacts WHERE owner_id = ? AND saved = 1",
            (owner_id,),
        ).fetchall()
        old = [
            (row["id"], owner_id)
            for row in rows
            if now - datetime.fromisoformat(row["last_verified_at"]) >= SAVED_LIFETIME
        ]
        conn.executemany("DELETE FROM contacts WHERE id = ? AND owner_id = ? AND saved = 1", old)
    return len(old)


def _renew(
    conn: sqlite3.Connection, *, owner_id: str, contact_ids: list[int], now: datetime
) -> None:
    verified_at = _iso(now)
    expires_at = _iso(expires_at_for(saved=True, now=now))
    with transaction(conn):
        conn.executemany(
            "UPDATE contacts SET last_verified_at = ?, expires_at = ?"
            " WHERE id = ? AND owner_id = ? AND saved = 1",
            [(verified_at, expires_at, contact_id, owner_id) for contact_id in contact_ids],
        )


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat()
