"""Keep live listings and everything linked to them, and delete it all on time.

A listing lives 14 days from the day it is added. Every change is its own transaction, or joins the
one the caller has already opened (the caller then commits or rolls back).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any, get_args

from medici.listings.match import (
    Target,
    clean_email,
    name_words,
    text_in,
)
from medici.listings.models import (
    DraftKind,
    GuessStatus,
    Listing,
    ListingPerson,
    RawListing,
    listing_key,
)
from medici.listings.optouts import OptOuts
from medici.listings.schema import LISTINGS_DDL
from medici.profile.carry import carry_over
from medici.resume.schema import UserFacts
from medici.store.identity import PersonKey

LISTING_LIFE = timedelta(days=14)
MAX_LIVE_BOARDS = 200
MAX_PER_LABEL = {"recruiter": 1, "team": 2}
ALL_GUESSES_WRONG = "Every guess for this person was marked wrong."


@dataclass(frozen=True, slots=True)
class AddReport:
    """What happened to the rows given to ``add_listings``; the four numbers add up to them all."""

    added: int
    duplicate: int
    already_expired: int
    over_limit: int


def init_listings(conn: sqlite3.Connection) -> None:
    """Create the tables, and make deletions reach linked rows on this connection."""
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(LISTINGS_DDL)


@contextmanager
def write(conn: sqlite3.Connection) -> Iterator[None]:
    """All or nothing. Takes the write lock first, so a refresh and the app cannot interleave."""
    if conn.in_transaction:
        begin, commit = "SAVEPOINT listings", "RELEASE listings"
        rollback = ("ROLLBACK TO listings", "RELEASE listings")
    else:
        begin, commit, rollback = "BEGIN IMMEDIATE", "COMMIT", ("ROLLBACK",)
    conn.execute(begin)
    try:
        yield
    except BaseException:
        for statement in rollback:
            conn.execute(statement)
        raise
    conn.execute(commit)


def _iso(moment: datetime) -> str:
    """Fixed-width UTC text, so that text order is time order."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def _iso_or_now(moment: datetime | None) -> str:
    return _iso(datetime.now(UTC) if moment is None else moment)


# Listings


def add_listings(
    conn: sqlite3.Connection, rows: Sequence[RawListing], *, now: datetime
) -> AddReport:
    """Add new postings, skipping ones already here or already removed after their 14 days.

    At most 200 live listings may come from the job boards. The newest by posting date stay, except
    that a listing with people or drafts is never removed to make room.

    A description that names someone who opted out is blanked.
    """
    new_ids: set[int] = set()
    duplicate = expired = 0
    opt_outs = OptOuts.load(conn)
    # Before the write lock: hundreds of descriptions take seconds, and the app may have to write.
    ready = _checked(conn, rows, opt_outs)
    with write(conn):
        _remove_expired(conn, now)
        if (latest := OptOuts.load(conn)) != opt_outs:  # someone opted out in the meantime
            ready = _checked(conn, rows, latest)
        for key_hash, row in zip(map(_key_hash, rows), ready, strict=True):
            if conn.execute(
                "SELECT 1 FROM removed_listings WHERE key_hash = ?", (key_hash,)
            ).fetchone():
                expired += 1
            elif _fill_gaps(conn, key_hash, row):
                duplicate += 1
            else:
                new_ids.add(_insert(conn, key_hash, row, now))
        over_limit = len(new_ids & _trim_boards(conn))
    return AddReport(len(new_ids) - over_limit, duplicate, expired, over_limit)


def _key_hash(row: RawListing) -> str:
    # A pasted job may have no link; its text then tells it apart.
    key = listing_key(row.url) or json.dumps([row.company, row.title, row.description])
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _checked(
    conn: sqlite3.Connection, rows: Sequence[RawListing], opt_outs: OptOuts
) -> list[RawListing]:
    """The rows with the descriptions that may be kept."""
    companies: dict[str, str] = {}  # of the listings that these rows will make, by key
    ready = []
    for row in rows:
        key_hash = _key_hash(row)
        held = conn.execute(
            "SELECT company, description FROM listings WHERE key_hash = ?", (key_hash,)
        ).fetchone()
        # The listing keeps the company of its first source, and an opt-out names a company.
        company = held["company"] if held else companies.setdefault(key_hash, row.company)
        gap = held is None or held["description"] is None
        text = _description(row, company, opt_outs) if row.description and gap else None
        ready.append(replace(row, description=text))
    return ready


def _description(row: RawListing, company: str, opt_outs: OptOuts) -> str | None:
    """What may be kept of a description: "" when it names someone who opted out.

    When there is no telling whom it names, a text from the web is not kept, and a later refresh
    fills it in. What the user pasted is their own, and is checked by ``blank_opted_out`` later.
    """
    if not opt_outs.can_tell:
        return row.description if row.source == "pasted" else None
    return "" if opt_outs.named_in(row.description or "", company) else row.description


def blank_opted_out(conn: sqlite3.Connection) -> int:
    """Check the descriptions that are already here. Returns how many were blanked."""
    opt_outs = OptOuts.load(conn)
    if not opt_outs.digests or not opt_outs.can_tell:
        return 0
    rows = conn.execute(
        "SELECT id, company, description FROM listings WHERE description != ''"
    ).fetchall()
    # Not under the write lock. Whoever opts out meanwhile has them checked by ``forget_person``.
    naming = [(row["id"],) for row in rows if opt_outs.named_in(row["description"], row["company"])]
    with write(conn):
        _blank(conn, naming)
    return len(naming)


def _blank(conn: sqlite3.Connection, ids: Sequence[tuple[int]]) -> None:
    # Blank, not NULL: the next refresh fills in NULL and would bring the name back.
    conn.executemany("UPDATE listings SET description = '' WHERE id = ?", ids)


def _insert(conn: sqlite3.Connection, key_hash: str, row: RawListing, now: datetime) -> int:
    cur = conn.execute(
        """
        INSERT INTO listings (
            key_hash, source, company, title, url, locations, posted_at, company_domain,
            description, added_at, expires_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            key_hash,
            row.source,
            row.company,
            row.title,
            row.url,
            json.dumps(row.locations),
            _iso(row.posted_at) if row.posted_at else None,
            row.company_domain or None,
            row.description,
            _iso(now),
            _iso(now + LISTING_LIFE),
        ),
    )
    return int(cur.lastrowid)


def _fill_gaps(conn: sqlite3.Connection, key_hash: str, row: RawListing) -> bool:
    """Add what the first source lacked to a listing we have. False when we do not have it.

    A board listing that another source also has takes that source, which has no limit.
    """
    cur = conn.execute(
        """
        UPDATE listings SET
            source = CASE source WHEN 'boards' THEN ? ELSE source END,
            posted_at = COALESCE(posted_at, ?),
            company_domain = COALESCE(company_domain, ?),
            description = COALESCE(description, ?)
        WHERE key_hash = ?
        """,
        (
            row.source,
            _iso(row.posted_at) if row.posted_at else None,
            row.company_domain or None,
            row.description,
            key_hash,
        ),
    )
    return cur.rowcount > 0


def _trim_boards(conn: sqlite3.Connection) -> set[int]:
    """Delete board listings over the limit. No hash is kept: they did not live out their time."""
    rows = conn.execute(
        """
        SELECT id FROM listings WHERE source = 'boards'
        ORDER BY
            (
                EXISTS (SELECT 1 FROM listing_people WHERE listing_id = listings.id)
                OR EXISTS (SELECT 1 FROM listing_drafts WHERE listing_id = listings.id)
            ) DESC,
            posted_at DESC, id
        LIMIT -1 OFFSET ?
        """,
        (MAX_LIVE_BOARDS,),
    ).fetchall()
    conn.executemany("DELETE FROM listings WHERE id = ?", [(row["id"],) for row in rows])
    return {row["id"] for row in rows}


def list_live(conn: sqlite3.Connection, *, now: datetime) -> list[Listing]:
    """Live listings, newest posting first; undated ones last."""
    rows = conn.execute(
        "SELECT * FROM listings WHERE expires_at > ? ORDER BY posted_at DESC, id", (_iso(now),)
    )
    return [_to_listing(row) for row in rows]


def get_listing(conn: sqlite3.Connection, listing_id: int, *, now: datetime) -> Listing | None:
    row = conn.execute(
        "SELECT * FROM listings WHERE id = ? AND expires_at > ?", (listing_id, _iso(now))
    ).fetchone()
    return None if row is None else _to_listing(row)


def _to_listing(row: sqlite3.Row) -> Listing:
    raw = RawListing(
        source=row["source"],
        company=row["company"],
        title=row["title"],
        url=row["url"],
        locations=tuple(json.loads(row["locations"])),
        posted_at=datetime.fromisoformat(row["posted_at"]) if row["posted_at"] else None,
        company_domain=row["company_domain"],
        description=row["description"] or None,
    )
    return Listing(
        id=row["id"],
        raw=raw,
        added_at=datetime.fromisoformat(row["added_at"]),
        expires_at=datetime.fromisoformat(row["expires_at"]),
        description_left_out=row["description"] == "",  # NULL when there never was one
    )


def save_website(conn: sqlite3.Connection, listing_id: int, domain: str) -> None:
    """Add the company's domain to a listing that has none. One that is there stays."""
    with write(conn):
        conn.execute(
            "UPDATE listings SET company_domain = ? WHERE id = ? AND company_domain IS NULL",
            (domain, listing_id),
        )


def remove_expired(conn: sqlite3.Connection, *, now: datetime) -> int:
    """Delete listings at the end of their 14 days with their people, guesses and drafts."""
    with write(conn):
        return _remove_expired(conn, now)


def _remove_expired(conn: sqlite3.Connection, now: datetime) -> int:
    cutoff = (_iso(now),)
    conn.execute(
        "INSERT OR IGNORE INTO removed_listings"
        " SELECT key_hash FROM listings WHERE expires_at <= ?",
        cutoff,
    )
    return conn.execute("DELETE FROM listings WHERE expires_at <= ?", cutoff).rowcount


def _require_live(conn: sqlite3.Connection, listing_id: int, now: str) -> None:
    if not conn.execute(
        "SELECT 1 FROM listings WHERE id = ? AND expires_at > ?", (listing_id, now)
    ).fetchone():
        raise LookupError("no live listing with this id")


# People and email guesses


def save_people(
    conn: sqlite3.Connection, listing_id: int, people: Sequence[ListingPerson], *, now: datetime
) -> None:
    """Replace a listing's people with new research, best first.

    People whose guess the user confirmed stay as they are. Addresses marked wrong on this listing
    are dropped from the new guesses. At most one recruiter and two team members are kept.
    """
    with write(conn):
        _require_live(conn, listing_id, _iso(now))
        conn.execute(
            "DELETE FROM listing_people WHERE listing_id = ? AND guess_status != 'confirmed'",
            (listing_id,),
        )
        places = dict(MAX_PER_LABEL)
        names = set()
        for confirmed in _people(conn, listing_id):
            places[confirmed.label] -= 1
            names.add(name_words(confirmed.name))
        wrong = _wrong_emails(conn, listing_id)
        for person in people:
            if places[person.label] <= 0 or name_words(person.name) in names:
                continue
            places[person.label] -= 1
            names.add(name_words(person.name))
            unconfirmed = replace(person, guess_status="unconfirmed")
            _insert_person(conn, listing_id, _without(unconfirmed, wrong))


def _insert_person(conn: sqlite3.Connection, listing_id: int, person: ListingPerson) -> None:
    conn.execute(
        """
        INSERT INTO listing_people (
            listing_id, name, role_text, label, confidence, source_url, excerpt,
            company_confirmed, email, email_alternate, email_sources, no_guess_reason, guess_status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            listing_id,
            person.name,
            person.role_text,
            person.label,
            person.confidence,
            person.source_url,
            person.excerpt,
            int(person.company_confirmed),
            person.email,
            person.email_alternate,
            json.dumps(person.email_sources),
            person.no_guess_reason,
            person.guess_status,
        ),
    )


def list_people(
    conn: sqlite3.Connection, listing_id: int, *, now: datetime
) -> list[ListingPerson]:
    """The recruiter first, then team members. Empty when the listing has expired."""
    if get_listing(conn, listing_id, now=now) is None:
        return []
    return _people(conn, listing_id)


def _people(conn: sqlite3.Connection, listing_id: int) -> list[ListingPerson]:
    rows = conn.execute(
        "SELECT * FROM listing_people WHERE listing_id = ? ORDER BY label, id", (listing_id,)
    )
    return [_to_person(row) for row in rows]


def _to_person(row: sqlite3.Row) -> ListingPerson:
    return ListingPerson(
        id=row["id"],
        name=row["name"],
        role_text=row["role_text"],
        label=row["label"],
        confidence=row["confidence"],
        source_url=row["source_url"],
        excerpt=row["excerpt"],
        company_confirmed=bool(row["company_confirmed"]),
        email=row["email"],
        email_alternate=row["email_alternate"],
        email_sources=tuple(json.loads(row["email_sources"])),
        no_guess_reason=row["no_guess_reason"],
        guess_status=row["guess_status"],
    )


def set_guess_status(
    conn: sqlite3.Connection, person_id: int, status: str, *, now: datetime | None = None
) -> ListingPerson:
    """Record what the user learned about a guess, and return the person as they now stand.

    ``wrong`` applies to the address shown now: the alternate takes its place, unconfirmed. With no
    alternate left, the person has no guess and status ``wrong``.
    """
    if status not in get_args(GuessStatus):
        raise ValueError("status must be unconfirmed, confirmed or wrong")
    with write(conn):
        row = conn.execute(
            """
            SELECT p.* FROM listing_people p JOIN listings l ON l.id = p.listing_id
            WHERE p.id = ? AND l.expires_at > ?
            """,
            (person_id, _iso_or_now(now)),
        ).fetchone()
        if row is None:
            raise LookupError("no person with this id on a live listing")
        person = _to_person(row)
        if person.guess_status == status == "wrong":
            return person
        if person.email is None:
            raise ValueError("this person has no email guess to mark")
        # After "wrong" the question is open again: _withdraw puts the alternate in its place.
        stored = "unconfirmed" if status == "wrong" else status
        conn.execute("UPDATE listing_people SET guess_status = ? WHERE id = ?", (stored, person_id))
        if status == "wrong":
            _withdraw(conn, row["listing_id"], person)
        found = conn.execute("SELECT * FROM listing_people WHERE id = ?", (person_id,)).fetchone()
        return _to_person(found)


def _withdraw(conn: sqlite3.Connection, listing_id: int, person: ListingPerson) -> None:
    """Stop offering a person's current address to anyone unconfirmed on this listing."""
    conn.execute(
        "INSERT OR IGNORE INTO listing_wrong_emails VALUES (?, ?, ?)",
        (listing_id, clean_email(person.email), person.name),
    )
    wrong = _wrong_emails(conn, listing_id)
    for other in _people(conn, listing_id):
        if other.guess_status == "confirmed":
            continue
        fixed = _without(other, wrong)
        conn.execute(
            """
            UPDATE listing_people
            SET email = ?, email_alternate = ?, no_guess_reason = ?, guess_status = ?
            WHERE id = ?
            """,
            (
                fixed.email,
                fixed.email_alternate,
                fixed.no_guess_reason,
                fixed.guess_status,
                other.id,
            ),
        )


def _wrong_emails(conn: sqlite3.Connection, listing_id: int) -> set[str]:
    rows = conn.execute(
        "SELECT email FROM listing_wrong_emails WHERE listing_id = ?", (listing_id,)
    )
    return {row["email"] for row in rows}


def _without(person: ListingPerson, wrong: set[str]) -> ListingPerson:
    """The person with wrong addresses dropped and the alternate moved up if need be."""
    offered = [address for address in (person.email, person.email_alternate) if address]
    left = [address for address in offered if clean_email(address) not in wrong]
    if left == offered:
        return person
    if not left:
        return replace(
            person,
            email=None,
            email_alternate=None,
            no_guess_reason=ALL_GUESSES_WRONG,
            guess_status="wrong",
        )
    return replace(person, email=left[0], email_alternate=None)


def forget_person(conn: sqlite3.Connection, person: PersonKey) -> int:
    """Delete a person from every listing, live or not. Returns how many entries were deleted.

    Takes a ``PersonKey``. A name counts only together with a company; ValueError when nothing
    singles the person out. Email drafts on their listings, or naming them, go too, and so does a
    job description naming them. This does not record an opt-out: ``medici.optout`` does.
    """
    target = Target.of(person)
    with write(conn):
        rows = conn.execute(
            "SELECT p.*, l.company FROM listing_people p JOIN listings l ON l.id = p.listing_id"
        ).fetchall()
        if not target.people:
            # An address we hold says who this is, so cover entries saved without it.
            for row in rows:
                if _has_contact_point(target, row):
                    target.add_name(row["name"], row["company"])
        gone = [
            row
            for row in rows
            if _has_contact_point(target, row)
            or target.is_named(row["name"], row["company"])
            or target.email_in(row["excerpt"])
        ]
        conn.executemany("DELETE FROM listing_people WHERE id = ?", [(row["id"],) for row in gone])
        _forget_wrong_emails(conn, target)
        _forget_email_drafts(conn, target, {row["listing_id"] for row in gone})
        _forget_descriptions(conn, target)
    return len(gone)


def _has_contact_point(target: Target, row: sqlite3.Row) -> bool:
    return target.has_email(row["email"], row["email_alternate"])


def _forget_wrong_emails(conn: sqlite3.Connection, target: Target) -> None:
    rows = conn.execute(
        """
        SELECT w.listing_id, w.email, w.person_name, l.company
        FROM listing_wrong_emails w JOIN listings l ON l.id = w.listing_id
        """
    ).fetchall()
    gone = [
        (row["listing_id"], row["email"])
        for row in rows
        if target.has_email(row["email"]) or target.is_named(row["person_name"], row["company"])
    ]
    conn.executemany("DELETE FROM listing_wrong_emails WHERE listing_id = ? AND email = ?", gone)


def _forget_email_drafts(conn: sqlite3.Connection, target: Target, listing_ids: set[int]) -> None:
    rows = conn.execute(
        """
        SELECT d.listing_id, d.content, l.company
        FROM listing_drafts d JOIN listings l ON l.id = d.listing_id WHERE d.kind = 'email'
        """
    ).fetchall()
    gone = [
        (row["listing_id"],)
        for row in rows
        if row["listing_id"] in listing_ids
        or target.mentioned_in(text_in(json.loads(row["content"])), row["company"])
    ]
    conn.executemany("DELETE FROM listing_drafts WHERE listing_id = ? AND kind = 'email'", gone)


def _forget_descriptions(conn: sqlite3.Connection, target: Target) -> None:
    rows = conn.execute(
        "SELECT id, company, description FROM listings WHERE description IS NOT NULL"
    ).fetchall()
    naming = [
        (row["id"],) for row in rows if target.mentioned_in(row["description"], row["company"])
    ]
    _blank(conn, naming)


# Drafts and the user's own facts


def save_draft(
    conn: sqlite3.Connection,
    listing_id: int,
    kind: DraftKind,
    content: dict[str, Any],
    *,
    now: datetime | None = None,
) -> None:
    """Keep one email and one resume draft per listing; saving again replaces it."""
    if kind not in get_args(DraftKind):
        raise ValueError("kind must be email or resume")
    with write(conn):
        _require_live(conn, listing_id, _iso_or_now(now))
        conn.execute(
            "INSERT OR REPLACE INTO listing_drafts VALUES (?, ?, ?)",
            (listing_id, kind, json.dumps(content, ensure_ascii=False)),
        )


def get_draft(
    conn: sqlite3.Connection, listing_id: int, kind: str, *, now: datetime | None = None
) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT d.content FROM listing_drafts d JOIN listings l ON l.id = d.listing_id
        WHERE d.listing_id = ? AND d.kind = ? AND l.expires_at > ?
        """,
        (listing_id, kind, _iso_or_now(now)),
    ).fetchone()
    return None if row is None else json.loads(row["content"])


def list_drafts(conn: sqlite3.Connection, *, now: datetime) -> list[dict[str, Any]]:
    """Every draft on a live listing, with the role it is for."""
    rows = conn.execute(
        """
        SELECT l.company, l.title, l.url, d.kind, d.content
        FROM listing_drafts d JOIN listings l ON l.id = d.listing_id
        WHERE l.expires_at > ? ORDER BY l.id, d.kind
        """,
        (_iso(now),),
    )
    return [{**dict(row), "content": json.loads(row["content"])} for row in rows]


def delete_drafts(conn: sqlite3.Connection) -> None:
    """Delete every draft, on expired listings too."""
    with write(conn):
        conn.execute("DELETE FROM listing_drafts")


def save_facts(conn: sqlite3.Connection, facts: UserFacts) -> None:
    """Store the facts from the first facts form, replacing earlier ones. They do not expire.

    That form does not know the fields the profile added, so those are carried over from what is
    saved. The profile itself saves with ``write_profile``.
    """
    with write(conn):
        saved, preferences, _ = read_profile(conn)
        write_profile(conn, facts if saved is None else carry_over(facts, saved), preferences)


def read_profile(
    conn: sqlite3.Connection,
) -> tuple[UserFacts | None, dict[str, Any], int]:
    """The facts, the preferences and the version, all from the same moment."""
    content, preferences, version = conn.execute(
        "SELECT (SELECT content FROM user_facts), (SELECT preferences FROM user_profile),"
        " (SELECT version FROM user_profile)"
    ).fetchone()
    facts = None if content is None else UserFacts.from_dict(json.loads(content))
    return facts, json.loads(preferences or "{}"), version or 0


def write_profile(
    conn: sqlite3.Connection, facts: UserFacts | None, preferences: dict[str, Any]
) -> int:
    """Store both as they are, and raise the version. Returns the new version."""
    with write(conn):
        if facts is not None:
            conn.execute(
                "INSERT OR REPLACE INTO user_facts VALUES (1, ?)",
                (json.dumps(facts.to_dict(with_contact=True), ensure_ascii=False),),
            )
        conn.execute(
            """
            INSERT INTO user_profile VALUES (1, 1, ?)
            ON CONFLICT (id) DO UPDATE SET
                version = version + 1, preferences = excluded.preferences
            """,
            (json.dumps(preferences, ensure_ascii=False),),
        )
        return conn.execute("SELECT version FROM user_profile").fetchone()[0]


def delete_profile(conn: sqlite3.Connection, *, keep_preferences: bool) -> None:
    """Delete the facts, and the preferences too unless they are kept.

    The version goes up, so a page still showing what was deleted cannot save it back. Nothing is
    read, so facts that no longer load can still be deleted.
    """
    with write(conn):
        conn.execute("DELETE FROM user_facts")
        conn.execute(
            """
            INSERT INTO user_profile VALUES (1, 1, '{}')
            ON CONFLICT (id) DO UPDATE SET
                version = version + 1,
                preferences = CASE WHEN ? THEN preferences ELSE excluded.preferences END
            """,
            (keep_preferences,),
        )


def get_facts(conn: sqlite3.Connection) -> UserFacts | None:
    row = conn.execute("SELECT content FROM user_facts").fetchone()
    return None if row is None else UserFacts.from_dict(json.loads(row["content"]))
