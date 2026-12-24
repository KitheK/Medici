"""The names Medici has saved, so that the log mask can know them.

They stay in memory and are never written anywhere.
"""

from __future__ import annotations

from contextlib import closing, suppress
from pathlib import Path

from medici.listings.store import get_facts
from medici.store.db import connect

# A record may be made while a refresh is writing: do not hold the work up for long.
WAIT_BRIEFLY = "PRAGMA busy_timeout = 100"  # milliseconds


def saved_names(database: Path) -> set[str]:
    """Everyone found for a listing, every saved contact, and the user. Never creates the file.

    Raises if the database is locked or damaged; the mask then keeps the names it already has.
    """
    names: set[str] = set()
    if not database.is_file():
        return names
    with closing(connect(database)) as conn:
        conn.execute(WAIT_BRIEFLY)
        # One read lock for all of it, so a locked database is waited for once, not per table.
        conn.execute("BEGIN")
        conn.execute("SELECT name FROM sqlite_master").fetchall()
        # One at a time: a table that does not exist yet must not hide the others.
        for query in ("SELECT name FROM listing_people", "SELECT name FROM contacts"):
            with suppress(Exception):
                names.update(row["name"] for row in conn.execute(query))
        with suppress(Exception):
            facts = get_facts(conn)
            if facts and facts.contact:
                names.add(facts.contact.name)
    return names
