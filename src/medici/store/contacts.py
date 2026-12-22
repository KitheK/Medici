"""Save and read contacts; every row carries an owner, a company and expires_at."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from medici.store import identity, suppression
from medici.store.db import transaction

UNSAVED_RETENTION_DAYS = 30
SAVED_RETENTION_DAYS = 180


class SuppressedContactError(Exception):
    """Raised when saving a contact whose identifier is on the suppression list."""


def _current_time() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class StoredContact:
    id: int
    owner_id: str
    name: str
    company: str
    role_text: str
    source_url: str
    excerpt: str
    saved: bool
    last_verified_at: datetime
    expires_at: datetime
    created_at: datetime


def _iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat()


def _parse(iso: str) -> datetime:
    return datetime.fromisoformat(iso)


def expires_at_for(*, saved: bool, now: datetime) -> datetime:
    days = SAVED_RETENTION_DAYS if saved else UNSAVED_RETENTION_DAYS
    return now + timedelta(days=days)


def save_contact(
    conn: sqlite3.Connection,
    *,
    owner_id: str,
    name: str,
    company: str,
    role_text: str,
    source_url: str,
    excerpt: str,
    saved: bool,
    now: datetime,
    identifier: str,
    email: str | None = None,
    profile_url: str | None = None,
    suppression_key: bytes | None = None,
) -> int:
    """Save one contact for one owner, unless that person has opted out.

    ``identifier`` is the person's own email, profile URL or name; never pass a page that lists
    several people. Emails and profile URLs are kept only as HMACs, to match a later opt-out.
    """
    if not owner_id.strip():
        raise ValueError("owner_id must not be blank")
    if not identity.has_words(company):
        raise ValueError("company must not be blank")
    key = suppression_key if suppression_key is not None else suppression.suppression_key_from_env()
    person = identity.PersonKey(name, company, email, profile_url)
    identified = identity.person_from_identifier(identifier, company=company)
    contact_points = identity.contact_point_digests(person, key)
    contact_points |= identity.contact_point_digests(identified, key)
    digests = identity.lookup_digests(person, key) | identity.lookup_digests(identified, key)
    digests |= identity.excerpt_email_digests(excerpt, key)
    verified = _iso(now)
    with transaction(conn):
        if suppression.any_suppressed(conn, digests):
            raise SuppressedContactError("identifier is suppressed")
        cur = conn.execute(
            """
            INSERT INTO contacts (
                owner_id, name, company, role_text, source_url, excerpt, saved,
                contact_point_hmacs, last_verified_at, expires_at, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                owner_id,
                name,
                company,
                role_text,
                source_url,
                excerpt,
                int(saved),
                " ".join(sorted(contact_points)),
                verified,
                _iso(expires_at_for(saved=saved, now=now)),
                verified,
            ),
        )
    return int(cur.lastrowid)


def suppress_and_delete(
    conn: sqlite3.Connection, person: identity.PersonKey, *, key: bytes
) -> None:
    """Record an opt-out and delete that person's contacts for every owner, in one transaction."""
    digests = identity.opt_out_digests(person, key)
    if not digests:
        raise ValueError("an opt-out needs an email, a profile URL, or a name with a company")
    by_contact_point_only = digests == identity.contact_point_digests(person, key)
    with transaction(conn):
        rows = conn.execute(
            "SELECT id, name, company, excerpt, contact_point_hmacs FROM contacts"
        ).fetchall()
        if by_contact_point_only:
            # A stored email or URL tells us who this is, so cover copies saved without it. Never
            # the other way round: a shared mailbox would spread one opt-out to colleagues.
            for row in rows:
                if not digests.isdisjoint(row["contact_point_hmacs"].split()):
                    linked = identity.PersonKey(row["name"], row["company"])
                    digests = digests | identity.opt_out_digests(linked, key)
        suppression.insert_digests(conn, digests)
        matching = [(row["id"],) for row in rows if digests & _row_digests(row, key)]
        conn.executemany("DELETE FROM contacts WHERE id = ?", matching)


def _row_digests(row: sqlite3.Row, key: bytes) -> set[str]:
    person = identity.PersonKey(row["name"], row["company"])
    digests = identity.lookup_digests(person, key)
    digests |= identity.excerpt_email_digests(row["excerpt"], key)
    return digests | set(row["contact_point_hmacs"].split())


def _row_to_contact(row: sqlite3.Row) -> StoredContact:
    return StoredContact(
        id=int(row["id"]),
        owner_id=row["owner_id"],
        name=row["name"],
        company=row["company"],
        role_text=row["role_text"],
        source_url=row["source_url"],
        excerpt=row["excerpt"],
        saved=bool(row["saved"]),
        last_verified_at=_parse(row["last_verified_at"]),
        expires_at=_parse(row["expires_at"]),
        created_at=_parse(row["created_at"]),
    )


def get_contact(
    conn: sqlite3.Connection, contact_id: int, *, owner_id: str
) -> StoredContact | None:
    row = conn.execute(
        "SELECT * FROM contacts WHERE id = ? AND owner_id = ?", (contact_id, owner_id)
    ).fetchone()
    if row is None:
        return None
    return _row_to_contact(row)


def list_contacts(
    conn: sqlite3.Connection, *, owner_id: str, now: datetime | None = None
) -> list[StoredContact]:
    cutoff = _current_time() if now is None else now
    rows = conn.execute(
        "SELECT * FROM contacts WHERE owner_id = ? AND expires_at > ? ORDER BY id",
        (owner_id, _iso(cutoff)),
    ).fetchall()
    return [_row_to_contact(r) for r in rows]
