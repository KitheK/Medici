"""Re-verify a user's saved contacts, mark the ones whose page is gone stale, delete at 180 days.

A re-check fetches each saved entry's source page again, through ``medici.fetch.Fetcher``:

- If the page still names the person, the entry is verified. ``last_verified_at`` moves to now,
  the entry lives another 180 days, and any stale mark is cleared.
- If the page is gone (404 or 410), or no longer names the person, the entry is marked stale from
  that moment. Its ``last_verified_at`` stays where it was, so it still ages out on time.
- If the page cannot be read (a server error, a timeout, a robots skip), nothing changes. That
  says nothing about the person.

Entries 180 days past their last verification are deleted before any page is fetched, so a page
that comes back cannot revive one.

The stale mark lives in this module's own table, keyed by contact id. When a contact row is
deleted (by the user, by expiry or by an opt-out), the foreign key deletes its mark with it.
Every query is scoped by the user's id, and only saved entries are touched. Unsaved results keep
their own 30-day expiry.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http.client import HTTPException
from typing import Literal, Protocol
from urllib.error import HTTPError

from medici.contacts.validator import named_in_orders
from medici.fetch.allowlist import NotAllowed
from medici.fetch.fetcher import Page, ResponseTooLarge, Skipped, TooManyRedirects
from medici.network.save import list_saved
from medici.store.contacts import SAVED_RETENTION_DAYS, StoredContact, expires_at_for
from medici.store.db import transaction

SAVED_LIFETIME = timedelta(days=SAVED_RETENTION_DAYS)

# A page that answers with one of these is gone. Any other failure only means it could not be read.
GONE_STATUSES = frozenset({404, 410})
# OSError covers URLError (and so HTTPError), timeouts and dropped connections. HTTPException
# covers a body cut short, LookupError an unknown charset, ValueError a URL urllib cannot open.
_UNREADABLE = (
    OSError,
    HTTPException,
    LookupError,
    ValueError,
    NotAllowed,
    ResponseTooLarge,
    TooManyRedirects,
)

CHECKS_TABLE = "saved_contact_checks"
CHECKS_DDL = f"""
CREATE TABLE IF NOT EXISTS {CHECKS_TABLE} (
    contact_id INTEGER PRIMARY KEY REFERENCES contacts(id) ON DELETE CASCADE,
    stale_since TEXT NOT NULL
);
"""

Read = Page | Literal["gone", "unreachable"]


class PageSource(Protocol):
    """What a re-check needs from ``medici.fetch.Fetcher``."""

    def get(self, url: str) -> Page | Skipped: ...


@dataclass(frozen=True, slots=True)
class ReverifyReport:
    """What one re-check of a user's saved contacts found. Ids are in saving order."""

    checked_at: datetime
    verified: tuple[int, ...]
    gone: tuple[int, ...]
    unreachable: tuple[int, ...]
    deleted: int


def init_checks(conn: sqlite3.Connection) -> None:
    """Create the table that holds stale marks. Safe to repeat."""
    with transaction(conn):
        conn.execute(CHECKS_DDL)


def reverify_saved(
    conn: sqlite3.Connection, fetcher: PageSource, *, owner_id: str, now: datetime
) -> ReverifyReport:
    """Delete the user's entries 180 days past verification, then re-check the rest.

    ``fetcher`` is a ``medici.fetch.Fetcher`` (anything with its ``get``). Give it the company
    hosts of the user's saved contacts: a page off its allowlist counts as unreachable, so its
    entries are never renewed and age out. Each source page is fetched once a run, whatever the
    number of entries saved from it.
    """
    if not isinstance(owner_id, str) or not owner_id.strip():
        raise ValueError("a re-check needs the user's id")
    if not isinstance(now, datetime) or now.tzinfo is None:
        raise ValueError("now must be a time with its zone")
    init_checks(conn)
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
        elif page != "gone" and _still_names(contact.name, page.markdown):
            verified.append(contact.id)
        else:
            gone.append(contact.id)
    _record(conn, owner_id=owner_id, verified=verified, gone=gone, now=now)
    return ReverifyReport(
        checked_at=now,
        verified=tuple(verified),
        gone=tuple(gone),
        unreachable=tuple(unreachable),
        deleted=deleted,
    )


def stale_since(conn: sqlite3.Connection, *, owner_id: str, contact_id: int) -> datetime | None:
    """When a re-check first found this entry's page gone. None if it is not stale or not theirs."""
    if not _has_checks(conn):
        return None
    row = conn.execute(
        f"""
        SELECT k.stale_since FROM {CHECKS_TABLE} k JOIN contacts c ON c.id = k.contact_id
        WHERE k.contact_id = ? AND c.owner_id = ? AND c.saved = 1
        """,
        (contact_id, owner_id),
    ).fetchone()
    return None if row is None else datetime.fromisoformat(row["stale_since"])


def is_stale(conn: sqlite3.Connection, *, owner_id: str, contact_id: int) -> bool:
    """True when the last re-check that could read this entry's page found it gone."""
    return stale_since(conn, owner_id=owner_id, contact_id=contact_id) is not None


def stale_marks(conn: sqlite3.Connection, *, owner_id: str) -> dict[int, datetime]:
    """The user's stale entries: contact id, and when a re-check first found the page gone."""
    if not _has_checks(conn):
        return {}
    rows = conn.execute(
        f"""
        SELECT k.contact_id, k.stale_since FROM {CHECKS_TABLE} k
        JOIN contacts c ON c.id = k.contact_id
        WHERE c.owner_id = ? AND c.saved = 1
        """,
        (owner_id,),
    )
    return {row["contact_id"]: datetime.fromisoformat(row["stale_since"]) for row in rows}


def list_stale(
    conn: sqlite3.Connection, *, owner_id: str, now: datetime | None = None
) -> list[StoredContact]:
    """The user's saved contacts that are stale and not yet expired, oldest first."""
    marked = stale_marks(conn, owner_id=owner_id)
    return [c for c in list_saved(conn, owner_id=owner_id, now=now) if c.id in marked]


def _read(fetcher: PageSource, url: str) -> Read:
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


def _still_names(name: str, page_text: str) -> bool:
    """True when the page names the person, and not while giving orders.

    The name, not the saved excerpt, is what must still be there. A person found through search
    carries the text the search result cited, which need not match the page word for word.
    Emphasis markers, letter case and Unicode form are ignored on both sides, so an unchanged page
    that sets the name in bold still names them.
    """
    words = _plain(name).split()
    if not words:
        return False
    text = _plain(page_text)
    pattern = r"(?<!\w)" + r"\s+".join(map(re.escape, words)) + r"(?!\w)"
    return re.search(pattern, text) is not None and not named_in_orders(" ".join(words), text)


def _plain(text: str) -> str:
    """Text without Markdown emphasis markers, in one Unicode form and one letter case.

    An underscore inside a word (``untrusted_data``) is part of the word and stays.
    """
    return _EMPHASIS.sub("", unicodedata.normalize("NFKC", text)).casefold()


_EMPHASIS = re.compile(r"[*~`]+|(?<!\w)_+|_+(?!\w)")


def _has_checks(conn: sqlite3.Connection) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (CHECKS_TABLE,)
        ).fetchone()
        is not None
    )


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


def _record(
    conn: sqlite3.Connection,
    *,
    owner_id: str,
    verified: list[int],
    gone: list[int],
    now: datetime,
) -> None:
    """Renew the verified entries and clear their marks; mark the gone ones, keeping the first."""
    at = _iso(now)
    expires_at = _iso(expires_at_for(saved=True, now=now))
    mine = "SELECT id FROM contacts WHERE id = ? AND owner_id = ? AND saved = 1"
    with transaction(conn):
        conn.executemany(
            "UPDATE contacts SET last_verified_at = ?, expires_at = ?"
            " WHERE id = ? AND owner_id = ? AND saved = 1",
            [(at, expires_at, contact_id, owner_id) for contact_id in verified],
        )
        conn.executemany(
            f"DELETE FROM {CHECKS_TABLE} WHERE contact_id IN ({mine})",
            [(contact_id, owner_id) for contact_id in verified],
        )
        conn.executemany(
            f"INSERT OR IGNORE INTO {CHECKS_TABLE} (contact_id, stale_since)"
            " SELECT id, ? FROM contacts WHERE id = ? AND owner_id = ? AND saved = 1",
            [(at, contact_id, owner_id) for contact_id in gone],
        )


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat()
