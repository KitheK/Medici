"""What Medici holds about the user in its database: count it, give it to them, delete it.

Keys and logos are files, so `medici.api.data` handles those.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any

from medici.listings import store as listings
from medici.network import LOCAL_OWNER
from medici.network.save import export_saved, list_saved
from medici.profile.sections import shown
from medici.profile.store import load
from medici.resume.schema.facts import UserFacts


def counts(conn: sqlite3.Connection, *, now: datetime) -> dict[str, int]:
    return {
        "facts": _facts_in(load(conn).facts),
        "drafts": len(listings.list_drafts(conn, now=now)),
        "saved_people": len(list_saved(conn, owner_id=LOCAL_OWNER, now=now)),
        # One opt-out stores several hashes, all with the moment it was made.
        "opt_outs": conn.execute("SELECT COUNT(DISTINCT created_at) FROM suppressions").fetchone()[
            0
        ],
    }


def _facts_in(facts: UserFacts | None) -> int:
    """Each contact detail, school, job, project, skill, certificate and language is one fact."""
    if facts is None:
        return 0
    me = facts.contact
    details = [me.name, me.email, me.phone, me.city, *me.links] if me else []
    entries = (facts.schools, facts.employers, facts.projects, facts.tools, facts.certificates)
    return len(list(filter(None, details))) + sum(map(len, (*entries, facts.spoken_languages)))


def export(conn: sqlite3.Connection, *, now: datetime) -> dict[str, Any]:
    """Everything that is the user's, as plain data. Never a key, an opt-out or a hash."""
    profile = load(conn)
    facts = shown(profile.facts, profile.preferences)
    drafts = [
        # The number stands for a person only inside this database.
        {**draft, "content": {k: v for k, v in draft["content"].items() if k != "person_id"}}
        for draft in listings.list_drafts(conn, now=now)
    ]
    return {
        "exported_at": now.isoformat(),
        "preferences": facts.pop("preferences"),
        "facts": facts,
        "drafts": drafts,
        "saved_people": export_saved(conn, owner_id=LOCAL_OWNER, now=now)["contacts"],
    }


def delete_facts(conn: sqlite3.Connection) -> None:
    """Only the facts. A page still open on them can no longer save them back."""
    listings.delete_profile(conn, keep_preferences=True)


def delete_everything(conn: sqlite3.Connection) -> None:
    """Facts, preferences, drafts and saved people, all or none. Opt-outs stay."""
    with listings.write(conn):
        listings.delete_profile(conn, keep_preferences=False)
        listings.delete_drafts(conn)
        # Whoever they were saved for: a database from the first release has another owner's name.
        conn.execute("DELETE FROM contacts")
