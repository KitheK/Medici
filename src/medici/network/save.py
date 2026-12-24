"""Save, delete and export a user's saved contacts.

Nothing saves without a click: ``save_on_click`` takes a ``SaveClick``, which only a request
handler builds from the user's own action, and nothing else in Medici stores a contact as saved
(``tests/network/test_save.py`` checks the source). Every query is scoped by the user's id.
Opted-out people cannot be saved: the store checks the suppression list on every save.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from medici.listings.models import ListingPerson
from medici.store import identity
from medici.store.contacts import StoredContact, get_contact, list_contacts, save_contact
from medici.store.db import transaction


@dataclass(frozen=True, slots=True)
class SaveClick:
    """The user clicked "Save" on one person found for one listing."""

    owner_id: str
    company: str
    person: ListingPerson
    clicked_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.owner_id, str) or not self.owner_id.strip():
            raise ValueError("a save needs the user's id")
        if not isinstance(self.company, str) or not identity.has_words(self.company):
            raise ValueError("a save needs the person's company")
        if not isinstance(self.person, ListingPerson) or not self.person.name.strip():
            raise ValueError("a save needs a person")
        if not isinstance(self.clicked_at, datetime) or self.clicked_at.tzinfo is None:
            raise ValueError("clicked_at must be a time with its zone")


def save_on_click(
    conn: sqlite3.Connection, click: SaveClick, *, key: bytes | None = None
) -> StoredContact:
    """Save the clicked person to the user's list and return the entry.

    Saving someone already on the list returns that entry. Raises ``SuppressedContactError``
    when the person has opted out, and ``TypeError`` for anything that is not a click.
    """
    if not isinstance(click, SaveClick):
        raise TypeError("only a SaveClick saves a contact")
    person = click.person
    already = _find(conn, click.owner_id, person.name, click.company, now=click.clicked_at)
    if already is not None:
        return already
    contact_id = save_contact(
        conn,
        owner_id=click.owner_id,
        name=person.name,
        company=click.company,
        role_text=person.role_text,
        source_url=person.source_url,
        excerpt=person.excerpt,
        saved=True,
        now=click.clicked_at,
        identifier=person.email or person.name,
        email=person.email,
        suppression_key=key,
    )
    saved = get_contact(conn, contact_id, owner_id=click.owner_id)
    if saved is None:  # pragma: no cover - the row was written in this call
        raise LookupError("the saved contact could not be read back")
    return saved


def list_saved(
    conn: sqlite3.Connection, *, owner_id: str, now: datetime | None = None
) -> list[StoredContact]:
    """The user's saved contacts that have not expired, oldest first."""
    return [c for c in list_contacts(conn, owner_id=owner_id, now=now) if c.saved]


def delete_saved(conn: sqlite3.Connection, *, owner_id: str, contact_id: int) -> bool:
    """Delete one of the user's saved contacts. False when it is not theirs or already gone."""
    with transaction(conn):
        cur = conn.execute(
            "DELETE FROM contacts WHERE id = ? AND owner_id = ? AND saved = 1",
            (contact_id, owner_id),
        )
    return cur.rowcount > 0


def delete_all_saved(conn: sqlite3.Connection, *, owner_id: str) -> int:
    """Delete every saved contact of one user. Returns how many were deleted."""
    with transaction(conn):
        cur = conn.execute("DELETE FROM contacts WHERE owner_id = ? AND saved = 1", (owner_id,))
    return cur.rowcount


def export_saved(conn: sqlite3.Connection, *, owner_id: str, now: datetime) -> dict[str, Any]:
    """The user's saved contacts as plain JSON-ready data, for download.

    Holds what the user saw when they saved each person and when it expires; never the owner id
    or the keyed hashes the store keeps to match opt-outs.
    """
    return export_contacts(list_saved(conn, owner_id=owner_id, now=now), now=now)


def export_contacts(contacts: Iterable[StoredContact], *, now: datetime) -> dict[str, Any]:
    return {
        "exported_at": now.isoformat(),
        "contacts": [
            {
                "name": c.name,
                "company": c.company,
                "role_text": c.role_text,
                "source_url": c.source_url,
                "excerpt": c.excerpt,
                "saved_at": c.created_at.isoformat(),
                "last_verified_at": c.last_verified_at.isoformat(),
                "expires_at": c.expires_at.isoformat(),
            }
            for c in contacts
        ],
    }


def person_key(name: str, company: str) -> tuple[str, str]:
    """What makes two entries the same person on one list, whatever the case and spacing."""
    return " ".join(name.casefold().split()), " ".join(company.casefold().split())


def _find(
    conn: sqlite3.Connection, owner_id: str, name: str, company: str, *, now: datetime
) -> StoredContact | None:
    wanted = person_key(name, company)
    for contact in list_saved(conn, owner_id=owner_id, now=now):
        if person_key(contact.name, contact.company) == wanted:
            return contact
    return None
