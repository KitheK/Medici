"""Fake stages with invented companies and people, for `--demo` and the tests.

Everything is in memory and ends with the program. Nothing here contacts anyone or touches the
user's own keys, files or database.
"""

from __future__ import annotations

import re
import sqlite3
import threading
import time
import weakref
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from itertools import count
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit

from medici.api.schemas import RESUME_FIELDS
from medici.api.stages import Stages
from medici.drafts import NAME_PLACEHOLDER as NO_NAME
from medici.drafts.email import SIGN_OFF
from medici.listings.store import get_facts, init_listings, write_profile
from medici.model.providers import IN_APP, PROVIDERS
from medici.network import LOCAL_OWNER
from medici.network.save import export_contacts, person_key
from medici.posting.models import Posting
from medici.profile import data as profile_data
from medici.resume.prompt.generate import facts_to_resume_document
from medici.resume.schema.facts import (
    EducationEntry,
    ExperienceEntry,
    ProjectEntry,
    ResumeDocument,
    UserFacts,
)
from medici.settings.choice import DEFAULT, Choice, ChoiceRefused
from medici.settings.keys import ANTHROPIC, NAMES, OPT_OUTS, Key, KeyRefused
from medici.settings.keystore import KeyStoreError
from medici.store.contacts import StoredContact, expires_at_for
from medici.store.db import init_schema

LIFE = timedelta(days=14)


@dataclass(frozen=True, slots=True)
class RawListing:
    source: str
    company: str
    title: str
    url: str
    locations: tuple[str, ...]
    posted_at: datetime | None
    company_domain: str | None = None
    description: str | None = None


@dataclass(frozen=True, slots=True)
class Listing:
    id: int
    raw: RawListing
    added_at: datetime
    expires_at: datetime
    description_left_out: bool = False


@dataclass(frozen=True, slots=True)
class Person:
    id: int | None
    name: str
    role_text: str
    label: str
    confidence: str
    source_url: str
    excerpt: str
    company_confirmed: bool
    email: str | None = None
    email_alternate: str | None = None
    email_sources: tuple[str, ...] = ()
    no_guess_reason: str | None = None
    guess_status: str = "unconfirmed"
    email_sources_agree: bool | None = None


# (source, company, slug, title, places, days since posted, days since added)
_JOBS = (
    (
        "simplify",
        "Brightloom Analytics",
        "brightloom",
        "Data engineering intern, summer 2027",
        ("Toronto, ON",),
        0,
        0,
    ),
    (
        "canadian",
        "Copperleaf Robotics",
        "copperleaf",
        "Embedded software co-op",
        ("Waterloo, ON", "Kitchener, ON"),
        1,
        1,
    ),
    (
        "boards",
        "Saltmarsh Health",
        "saltmarsh",
        "Junior backend developer",
        ("Remote in Canada",),
        1,
        0,
    ),
    (
        "simplify",
        "Northquill Games",
        "northquill",
        "Gameplay programming intern",
        ("Montréal, QC",),
        2,
        2,
    ),
    (
        "boards",
        "Pinegrove Energy",
        "pinegrove",
        "New graduate software engineer",
        ("Calgary, AB",),
        3,
        3,
    ),
    (
        "canadian",
        "Tidewater Mapping",
        "tidewater",
        "Geospatial developer intern",
        ("Halifax, NS", "Remote in Canada"),
        4,
        4,
    ),
    ("boards", "Ferngate Payments", "ferngate", "Site reliability intern", ("Toronto, ON",), 5, 5),
    ("simplify", "Quillstone Press", "quillstone", "Web developer co-op", ("Ottawa, ON",), 7, 7),
    (
        "canadian",
        "Amberfield Foods",
        "amberfield",
        "Business systems and data quality analyst, new graduate rotation program",
        ("Mississauga, ON", "Winnipeg, MB", "Vancouver, BC"),
        9,
        9,
    ),
    (
        "boards",
        "Kestrel & Vane Aerospace",
        "kestrelvane",
        "Flight software intern",
        ("Vancouver, BC",),
        11,
        11,
    ),
    (
        "simplify",
        "Mosswood Learning",
        "mosswood",
        "Machine learning intern",
        ("Edmonton, AB",),
        13,
        13,
    ),
)
_NEW_JOBS = (
    ("boards", "Lanternfish Audio", "lanternfish", "Audio tools intern", ("Toronto, ON",), 0, 0),
    (
        "canadian",
        "Harrowgate Rail",
        "harrowgate",
        "Junior full-stack developer",
        ("Québec City, QC",),
        0,
        0,
    ),
)
_TEAMS = (
    (
        ("Marisol Fennimore", "Early talent recruiter"),
        ("Tobias Wrenfield", "Senior data engineer"),
        ("Ines Okonjo-Hale", "Engineering manager, platform"),
    ),
    (
        ("Dorian Pellwick", "Campus recruitment lead"),
        ("Saoirse Lindqvale", "Firmware developer"),
        ("Matteo Brackenridge", "Team lead, controls"),
    ),
    (
        ("Annika Thorsby", "Talent partner, technology"),
        ("Rafi Castellane", "Backend developer"),
        ("Greta Moorhollow", "Staff engineer"),
    ),
)
_ABOUT = (
    "You will join a small team, ship real work in your first month and have a mentor for the whole"
    " term.\n\nWe look for curiosity, clear writing and some experience with Python or a similar"
    " language. Knowing databases, SQL or Docker helps."
)
_FACTS = {
    "contact": {
        "name": "Rowan Ellery-Marsh",
        "email": "rowan@example.test",
        "phone": "+1 555 0142",
        "city": "Guelph, ON",
        "links": ["https://example.test/rowan"],
    },
    "employers": [
        {
            "name": "Fernhill Public Library",
            "title": "Web assistant",
            "location": "Guelph, ON",
            "start": "May 2025",
            "end": "Aug 2025",
            "kind": "internship",
            "bullets": [
                "Rebuilt the events page in Python and Flask",
                "Cut the time to post an event from 20 minutes to 5",
            ],
        },
    ],
    "schools": [
        {
            "name": "Fernhill College",
            "degree": "BSc in Computer Science",
            "location": "Guelph, ON",
            "start": "Sep 2023",
            "end": "Apr 2027",
            "expected": True,
            "awards": ["Fernhill Entrance Award"],
            "courses": ["Databases", "Operating Systems"],
        },
    ],
    "tools": ["Python", "SQL", "Flask", "Git"],
    "tool_groups": {"languages": ["Python", "SQL"], "frameworks": ["Flask"], "tools": ["Git"]},
    "certificates": ["Standard First Aid"],
    "spoken_languages": ["English", "French"],
    "projects": [
        {
            "name": "Bus arrivals board",
            "start": "Jan 2026",
            "end": "Mar 2026",
            "tools": ["Python", "SQL"],
            "bullets": ["Shows arrival times for 12 stops"],
            "link": "https://example.test/bus-board",
        },
    ],
}


def _raw(job: tuple[Any, ...], now: datetime) -> RawListing:
    source, company, slug, title, places, posted, _added = job
    return RawListing(
        source=source,
        company=company,
        title=title,
        url=f"https://jobs.example.test/{slug}/{1000 + len(title)}",
        locations=places,
        posted_at=now - timedelta(days=posted, hours=2),
        company_domain=f"{slug}.example.test",
        # One has none, as most roles from the job lists do.
        description=None if slug == "quillstone" else f"{company} is hiring: {title}.\n\n{_ABOUT}",
    )


def _people(listing: Listing) -> list[Person]:
    if listing.raw.company == "Mosswood Learning":
        return []  # so the demo also shows a search that finds nobody
    domain = listing.raw.company_domain or "company.example.test"
    team_idx = (listing.id - 1) % len(_TEAMS)
    out = []
    for place, (name, role) in enumerate(_TEAMS[team_idx]):
        first, last = name.lower().split(" ", 1)
        on_site = place != 2
        source = f"https://{domain}/team" if on_site else "https://directory.example.test/people"
        company = listing.raw.company
        if on_site:
            excerpt = f"{name}, {role} at {company}. Contact for internships and co-ops."
        else:
            excerpt = f"{name}, {role}. Works at {company}."
        person = Person(
            id=None,
            name=name,
            role_text=role,
            label="recruiter" if place == 0 else "team",
            confidence=("high", "medium", "low")[place],
            source_url=source,
            excerpt=excerpt,
            company_confirmed=on_site,
        )
        if "-" in last:
            reason = "the name is not a plain first and last name"
            out.append(replace(person, no_guess_reason=reason))
            continue
        out.append(
            replace(
                person,
                email=f"{first}.{last}@{domain}",
                email_alternate=f"{first[0]}{last}@{domain}",
                email_sources=(
                    "https://formats.example.test/a",
                    "https://directory.example.test/b",
                ),
                email_sources_agree=place != 0,
            )
        )
    return out


class DemoDatabase:
    """The user's profile, in a real database that is only in this program's memory.

    Each request opens its own connection, as in the app: a connection must stay on its thread.
    The first one is kept open, because the database is gone once nobody has it open.
    """

    _numbers = count(1)

    def __init__(self, facts: UserFacts | None) -> None:
        self._address = f"file:/medici-demo-{next(self._numbers)}?vfs=memdb"
        self._first = self._open()
        weakref.finalize(self, self._first.close)
        init_schema(self._first)
        init_listings(self._first)
        if facts is not None:
            write_profile(self._first, facts, {})

    def _open(self) -> sqlite3.Connection:
        # Not checked: the first is opened on one thread and may be closed on another.
        conn = sqlite3.connect(self._address, uri=True, timeout=20, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = self._open()
        try:
            yield conn
        finally:
            conn.close()


DEMO_KEY = "demo-key"


class DemoChoice:
    """Stands in for `medici.settings.choice`, in memory. It changes no answer in the demo."""

    refused = ChoiceRefused
    store_error = KeyStoreError

    def __init__(self) -> None:
        self.forget()

    def current(self) -> Choice:
        return self._now

    def save(self, writing: Any, search: Any, agreed: Sequence[Any]) -> Choice:
        searching = [name for name in IN_APP if PROVIDERS[name].search]
        if writing not in IN_APP or not (search is None or search in searching):
            raise ChoiceRefused("invalid", "Choose one of the providers listed.")
        given = self._now.agreed | {name for name in IN_APP if name in agreed}
        if PROVIDERS[writing].agreement and writing not in given:
            label = PROVIDERS[writing].label
            raise ChoiceRefused("agreement_needed", f"Read and accept the note on {label} first.")
        self._now = Choice(writing, search, given)
        return self._now

    def forget(self) -> None:
        self._now = Choice(DEFAULT, DEFAULT)


class DemoKeys:
    """Stands in for `medici.settings.keys`. It never sees a real key, stored or in the terminal.

    It takes one made-up key and refuses every other, so a real one pasted here by mistake is not
    kept, and says so. No service is ever asked about a key.
    """

    names = NAMES
    refused = KeyRefused
    store_error = KeyStoreError

    def __init__(self, choice: DemoChoice | None = None) -> None:
        self._set = {ANTHROPIC, OPT_OUTS}  # the others are left to add, to try the page
        self._choice = choice or DemoChoice()

    def state(self, name: str, *, opt_outs_exist: bool = False) -> Key:
        if name not in NAMES:
            raise KeyRefused("unknown", "Medici has no key with this name.")
        return Key(name, "set", "medici") if name in self._set else Key(name, "not_set", None)

    def save(self, name: str, value: object) -> Key:
        self._may_change(name)
        if value != DEMO_KEY:
            raise KeyRefused(
                "invalid",
                f"This is the demo: it keeps no real key, so nothing was saved. Type {DEMO_KEY} to"
                " see what this page does.",
            )
        self._set.add(name)
        return self.state(name)

    def is_kept(self, name: str) -> bool:
        return name in self._set

    def forget_choice(self) -> None:
        self._choice.forget()

    def forget_retired(self) -> None:
        """The demo never kept one."""

    def create(self, name: str, *, opt_outs_exist: bool) -> Key:
        if name == OPT_OUTS:
            raise KeyRefused("already_set", "There is already an opt-out key.")
        self.state(name)
        raise KeyRefused("fixed", "This key comes from the service. Medici cannot make one.")

    def delete(self, name: str) -> Key:
        self._may_change(name)
        self._set.discard(name)
        return self.state(name)

    def test(self, name: str) -> str:
        self._may_change(name)
        raise KeyRefused(
            "demo",
            "This is the demo: it keeps no keys and asks no service, so nothing was tested. Open"
            " Medici without --demo to use your own.",
        )

    def has_opt_outs(self, _conn: Any) -> bool:
        return False

    def _may_change(self, name: str) -> None:
        self.state(name)
        if name == OPT_OUTS:
            raise KeyRefused("fixed", "The opt-out key cannot be changed here.")


class DemoStore:
    """The functions of `medici.listings.store`, in memory. The connection is for facts only."""

    RawListing = RawListing
    get_facts = staticmethod(get_facts)

    def __init__(self, now: datetime) -> None:
        self._lock = threading.RLock()
        self._listings: dict[int, Listing] = {}
        self._people: dict[int, list[Person]] = {}
        self._drafts: dict[tuple[int, str], dict[str, Any]] = {}
        self._opted_out: set[str] = set()
        self._saved: list[StoredContact] = []
        self._next_id = 0
        for job in _JOBS:
            self.add_listings(None, [_raw(job, now)], now=now - timedelta(days=job[6], hours=1))
        second = self._listings[2]
        self.save_people(None, second.id, _people(second), now=now)

    def _id(self) -> int:
        self._next_id += 1
        return self._next_id

    @staticmethod
    def listing_key(url: str) -> str:
        parts = urlsplit(url)
        return f"{parts.netloc}{parts.path}"

    def add_listings(self, _conn: Any, rows: Sequence[RawListing], *, now: datetime) -> Any:
        added = duplicate = 0
        with self._lock:
            keys = {self.listing_key(row.raw.url) for row in self._listings.values()}
            for raw in rows:
                if self.listing_key(raw.url) in keys:
                    duplicate += 1
                    continue
                listing_id = len(self._listings) + 1
                self._listings[listing_id] = Listing(listing_id, raw, now, now + LIFE)
                added += 1
        return SimpleNamespace(added=added, duplicate=duplicate, already_expired=0, over_limit=0)

    def list_live(self, _conn: Any, *, now: datetime) -> list[Listing]:
        with self._lock:
            return [row for row in self._listings.values() if row.expires_at > now]

    def get_listing(self, _conn: Any, listing_id: int, *, now: datetime) -> Listing | None:
        with self._lock:
            row = self._listings.get(listing_id)
        return row if row and row.expires_at > now else None

    def save_people(
        self, _conn: Any, listing_id: int, people: Sequence[Person], *, now: datetime
    ) -> None:
        with self._lock:
            kept = [p for p in self._people.get(listing_id, []) if p.guess_status == "confirmed"]
            names = {p.name for p in kept} | self._opted_out
            fresh = [replace(p, id=self._id()) for p in people if p.name not in names]
            self._people[listing_id] = [*kept, *fresh]

    def list_people(self, _conn: Any, listing_id: int, *, now: datetime) -> list[Person]:
        with self._lock:
            return list(self._people.get(listing_id, []))

    def set_guess_status(self, _conn: Any, person_id: int, status: str) -> Person:
        with self._lock:
            for people in self._people.values():
                for place, person in enumerate(people):
                    if person.id == person_id:
                        people[place] = _marked(person, status)
                        return people[place]
        raise LookupError("no such person")

    def save_draft(self, _conn: Any, listing_id: int, kind: str, content: dict[str, Any]) -> None:
        with self._lock:
            self._drafts[listing_id, kind] = content

    def get_draft(self, _conn: Any, listing_id: int, kind: str) -> dict[str, Any] | None:
        with self._lock:
            return self._drafts.get((listing_id, kind))

    def opt_out(self, _conn: Any, person: Person, _company: str) -> None:
        with self._lock:
            self._opted_out.add(person.name)
            self._saved = [row for row in self._saved if row.name != person.name]
            for listing_id, people in self._people.items():
                kept = [p for p in people if p.name != person.name]
                if len(kept) != len(people):
                    self._people[listing_id] = kept
                    self._drafts.pop((listing_id, "email"), None)

    def opt_out_request(self, conn: Any, name: str, company: str, email: str | None) -> None:
        """Leave out whoever the name and company, or the email, points to, like the real stage."""
        with self._lock:
            self._opted_out.add(name)
            wanted = person_key(name, company)
            self._saved = [r for r in self._saved if person_key(r.name, r.company) != wanted]
            matches = [
                person
                for listing_id, people in self._people.items()
                for person in people
                if (_fold(person.name), _fold(self._listings[listing_id].raw.company))
                == (_fold(name), _fold(company))
                or (email and _fold(email) in {_fold(person.email), _fold(person.email_alternate)})
            ]
        for person in matches:
            self.opt_out(conn, person, "")


class DemoSaved:
    """The saved list, in memory. Nothing here is ever re-checked, so nothing goes stale."""

    def __init__(self, store: DemoStore) -> None:
        self._store = store

    def save(self, _conn: Any, person: Person, company: str, *, now: datetime) -> StoredContact:
        store, wanted = self._store, person_key(person.name, company)
        with store._lock:
            for row in store._saved:
                if person_key(row.name, row.company) == wanted:
                    return row
            row = StoredContact(
                id=store._id(),
                owner_id=LOCAL_OWNER,
                name=person.name,
                company=company,
                role_text=person.role_text,
                source_url=person.source_url,
                excerpt=person.excerpt,
                saved=True,
                last_verified_at=now,
                expires_at=expires_at_for(saved=True, now=now),
                created_at=now,
            )
            store._saved.append(row)
            return row

    def list(self, _conn: Any, *, now: datetime) -> list[tuple[StoredContact, None]]:
        return [(row, None) for row in self._store._saved if row.expires_at > now]

    def delete(self, _conn: Any, contact_id: int) -> bool:
        with self._store._lock:
            kept = [row for row in self._store._saved if row.id != contact_id]
            found = len(kept) != len(self._store._saved)
            self._store._saved = kept
        return found

    def delete_all(self, _conn: Any) -> int:
        with self._store._lock:
            count, self._store._saved = len(self._store._saved), []
        return count

    def export(self, conn: Any, *, now: datetime) -> dict[str, Any]:
        return export_contacts((row for row, _stale in self.list(conn, now=now)), now=now)


class DemoData:
    """`medici.profile.data` for the demo: the facts are in its database, the rest in its store."""

    delete_facts = staticmethod(profile_data.delete_facts)

    def __init__(self, store: DemoStore) -> None:
        self._store, self._saved = store, DemoSaved(store)

    def counts(self, conn: Any, *, now: datetime) -> dict[str, int]:
        return {
            "facts": profile_data.counts(conn, now=now)["facts"],
            "drafts": len(self._drafts(now)),
            "saved_people": len(self._saved.list(conn, now=now)),
            "opt_outs": len(self._store._opted_out),
        }

    def export(self, conn: Any, *, now: datetime) -> dict[str, Any]:
        return {
            **profile_data.export(conn, now=now),
            "drafts": self._drafts(now),
            "saved_people": self._saved.export(conn, now=now)["contacts"],
        }

    def delete_everything(self, conn: Any) -> None:
        profile_data.delete_everything(conn)
        with self._store._lock:
            self._store._drafts.clear()
            self._store._saved = []

    def _drafts(self, now: datetime) -> list[dict[str, Any]]:
        with self._store._lock:
            held = sorted(self._store._drafts.items())
        return [
            {
                "company": role.raw.company,
                "title": role.raw.title,
                "url": role.raw.url,
                "kind": kind,
                "content": {k: v for k, v in content.items() if k != "person_id"},
            }
            for (listing_id, kind), content in held
            if (role := self._store.get_listing(None, listing_id, now=now))
        ]


def _fold(text: str | None) -> str:
    return " ".join((text or "").split()).casefold()


def _marked(person: Person, status: str) -> Person:
    if status == "confirmed":
        return replace(person, guess_status="confirmed")
    if person.email_alternate:
        return replace(person, email=person.email_alternate, email_alternate=None)
    reason = "Every guess for this person was marked wrong."
    return replace(person, email=None, no_guess_reason=reason, guess_status="wrong")


class DemoRefresh:
    def __init__(self, store: DemoStore, now: datetime, delay: float) -> None:
        self._store, self._delay = store, delay
        self._last = now - timedelta(hours=3)

    def run_if_due(self, conn: Any, *, now: datetime) -> dict[str, Any] | None:
        return self.run(conn, now=now) if now - self._last > timedelta(days=1) else None

    def last_run(self, _conn: Any) -> datetime:
        return self._last

    def run(self, conn: Any, *, now: datetime) -> dict[str, Any]:
        time.sleep(self._delay)
        report = self._store.add_listings(conn, [_raw(job, now) for job in _NEW_JOBS], now=now)
        self._last = now
        return {"added": report.added, "removed": 0, "failed": []}


class PdfError(Exception):
    pass


class PageLimitError(PdfError):
    pass


def _document(data: dict[str, Any]) -> ResumeDocument:
    """Like the real `document_from_edits`: text as typed, unfinished entries allowed."""
    entry = {
        "education": EducationEntry,
        "experience": ExperienceEntry,
        "projects": ProjectEntry,
    }
    sections = {
        section: tuple(
            kind(
                **{
                    key: tuple(value) if isinstance(value, list) else value
                    for key, value in item.items()
                }
            )
            for item in data.get(section, [])
        )
        for section, kind in entry.items()
    }
    lists = ("skills", "certificates", "spoken_languages")
    return ResumeDocument(**{key: tuple(data.get(key, [])) for key in lists}, **sections)


def _check_edits(doc: ResumeDocument, facts: UserFacts) -> list[str]:
    """A rough stand-in for `check_edits`, with its "Experience 2, bullet 1: ..." places."""
    known = " ".join(map(str, facts.to_dict(with_contact=True).values())).casefold()
    warnings: list[str] = []

    def check(place: str, text: str | None) -> None:
        if text and text.strip() and text.strip().casefold() not in known:
            warnings.append(f'{place}: "{text.strip()}" is not in your facts.')

    def bullets(place: str, items: tuple[str, ...]) -> None:
        for m, bullet in enumerate(items, 1):
            details = re.findall(r"(?<![.!?] )(?<!^)\b[A-Z][\w+#]*|\d+", bullet.strip())
            for detail in details:
                check(f"{place}, bullet {m}", detail)

    for n, school in enumerate(doc.education, 1):
        check(f"Education {n}, school", school.school)
        for m, award in enumerate(school.awards, 1):
            check(f"Education {n}, award {m}", award)
        for m, course in enumerate(school.courses, 1):
            check(f"Education {n}, course {m}", course)
    for n, job in enumerate(doc.experience, 1):
        check(f"Experience {n}, employer", job.employer)
        check(f"Experience {n}, title", job.title)
        bullets(f"Experience {n}", job.bullets)
    for n, project in enumerate(doc.projects, 1):
        check(f"Project {n}, name", project.name)
        check(f"Project {n}, link", project.link)
        bullets(f"Project {n}", project.bullets)
    for n, skill in enumerate(doc.skills, 1):
        check(f"Skill {n}", skill)
    for n, certificate in enumerate(doc.certificates, 1):
        check(f"Certificate {n}", certificate)
    for n, language in enumerate(doc.spoken_languages, 1):
        check(f"Spoken language {n}", language)
    return warnings


def _pdf_text(value: str) -> str:
    return value.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")


def _demo_pdf(doc: ResumeDocument, contact: Any = None, groups: Any = None) -> bytes:
    """A plain one-page PDF, so the demo needs no LaTeX. The heading is the user's own."""
    lines: list[tuple[int, str]] = []
    if contact is not None:
        lines.append((16, contact.name))
        reach = [contact.phone, contact.email, *contact.links]
        if any(reach):
            lines.append((10, " | ".join(part for part in reach if part)))
    data = doc.to_dict(complete=True)
    for section in RESUME_FIELDS:
        if data[section]:
            lines.append((14, section.capitalize()))
        for entry in data[section]:
            head = [str(value) for value in entry.values() if isinstance(value, str)]
            lines.append((10, " | ".join(head)))
            extras = [", ".join(entry[key]) for key in ("awards", "courses") if key in entry]
            lines += [(10, f"   -  {line}") for line in (*extras, *entry.get("bullets", []))]
    for title, items in (
        ("Skills", doc.skills),
        ("Certificates", doc.certificates),
        ("Spoken languages", doc.spoken_languages),
    ):
        if items:
            lines += [(14, title), (10, ", ".join(items))]
    if len(lines) > 44:
        raise PageLimitError("the demo resume is longer than one page")
    drawn, y = [], 740
    for size, text in lines:
        y -= size + 6
        drawn.append(f"BT /F1 {size} Tf 54 {y} Td ({_pdf_text(text[:110])}) Tj ET")
    stream = "\n".join(drawn).encode("latin-1", "replace")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    end = b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
    return out + end % (len(objects) + 1, start)


def _draft_email(
    posting: Posting, name: str, _role: str, facts: UserFacts, sign_off: str = ""
) -> Any:
    lines = [f"Hi {name.split()[0]},", f"I am applying for the {posting.title} role."]
    if facts.projects:
        project = facts.projects[0]
        tools = f" with {project.tools[0]}" if project.tools else ""
        lines.append(f"I recently built {project.name}{tools}.")
    lines += ["Could I ask you one question about the team?", "Thank you for your time."]
    lines.append(f"{sign_off or SIGN_OFF}\n{(facts.contact and facts.contact.name) or NO_NAME}")
    return SimpleNamespace(
        subject=f"Question about the {posting.title} role", body="\n\n".join(lines)
    )


def demo_stages(*, delay: float = 1.5, with_facts: bool = True) -> Stages:
    """`delay` stands in for the time real research, drafting and refreshing take."""
    now = datetime.now(UTC)
    store = DemoStore(now)
    database = DemoDatabase(UserFacts.from_dict(_FACTS) if with_facts else None)
    choice = DemoChoice()

    def research(conn: Any, listing_id: int, *, now: datetime) -> list[Person]:
        time.sleep(delay)
        listing = store.get_listing(conn, listing_id, now=now)
        store.save_people(conn, listing_id, _people(listing), now=now)
        return store.list_people(conn, listing_id, now=now)

    def draft_email(
        posting: Posting, name: str, role: str, facts: UserFacts, *, sign_off: str = ""
    ) -> Any:
        time.sleep(delay)
        return _draft_email(posting, name, role, facts, sign_off)

    def draft_resume(facts: UserFacts, _posting: str) -> ResumeDocument:
        time.sleep(delay)
        return facts_to_resume_document(facts)

    return Stages(
        demo=True,
        connect=database.connect,
        keys=DemoKeys(choice),
        choice=choice,
        store=store,
        research=research,
        draft_email=draft_email,
        draft_resume=draft_resume,
        resume=SimpleNamespace(
            document_from_edits=_document,
            check_edits=_check_edits,
            edited_pdf=_demo_pdf,
            pdf_error=PdfError,
            page_limit_error=PageLimitError,
        ),
        refresh=DemoRefresh(store, now, delay),
        opt_out=store.opt_out,
        opt_out_request=store.opt_out_request,
        saved=DemoSaved(store),
        data=DemoData(store),
    )
