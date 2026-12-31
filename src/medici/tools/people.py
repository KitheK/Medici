"""Find people for a role, check that their pages still name them, and leave someone out."""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import astuple, replace
from typing import Any
from urllib.parse import urlsplit

from medici.batch.runner import OptOutCheckFailed, run_batch
from medici.contacts.validator import is_valid_contact
from medici.email.evidence import normalise_domain
from medici.fetch import Fetcher, Page
from medici.listings import store
from medici.listings.models import Listing, ListingPerson
from medici.model.client import ModelClient, ModelError
from medici.network.verify import _read
from medici.optout.service import canonicalize_identifier, opt_out_person
from medici.posting.models import Posting
from medici.research.run import Tools
from medici.store.db import connect
from medici.store.identity import PersonKey, has_words
from medici.tools.base import (
    ROLE_ID,
    Call,
    NeedsConfirmation,
    Tool,
    ToolProblem,
    schema,
    text,
)
from medici.tools.registry import NO_ANSWER, NOT_SET_UP, SPENT, Session, tool
from medici.tools.view import ABOUT_UNTRUSTED

_NOWHERE = (
    "There is nowhere to look: this role gives no company website that Medici can read, and no "
    "web search is chosen. The user can choose one under Keys in their Medici profile."
)
_UNCHECKED = "The opt-outs could not be checked, so nobody was saved. Try again."
_CHECKS = {
    "still_there": "The company's page still has the quote.",
    "changed": "The page is there, but no longer has the quote.",
    "gone": "The page is gone.",
    "cannot_be_checked": "The page is not on the company's own site, or could not be read now. "
    "That says nothing about the person.",
}
_ADDRESS = re.compile(r"[^@\s/:]+@[^@\s/:]+\.[^@\s/:]+")
_MAX_NAME = 200
_MAX_ADDRESS = 254


def tools(session: Session) -> list[Tool]:
    return [
        tool(
            session,
            find_people,
            name="find_people",
            title="Find people for a role",
            description="Look for at most one suspected recruiter and two suspected team members "
            "on the company's own site and with web search, and save them for the role. Uses the "
            "user's AI provider and can take minutes. Asks the user before it replaces people "
            "they have not confirmed. Contacts nobody.",
            input_schema=schema({"role_id": ROLE_ID}),
            effects=("spend", "save", "replace"),
        ),
        tool(
            session,
            check_people,
            name="check_people",
            title="Check people again",
            description="Read the company pages that named a role's saved people again, and say "
            "for each whether the quote is still there. Changes nothing.",
            input_schema=schema({"role_id": ROLE_ID}),
            effects=("read",),
        ),
        tool(
            session,
            record_opt_out,
            name="record_opt_out",
            title="Record an opt-out",
            description="For someone who asked not to be contacted: leave them out for good, and "
            "delete them everywhere in Medici. It cannot be undone, so it always asks the user. "
            "Use it only when the user says that this person asked.",
            input_schema=schema(
                {
                    "name": text("The person's full name."),
                    "company": text("The company, as the role gives it."),
                },
                {"email": text("Their email address, if the user has it.")},
            ),
            effects=("delete",),
        ),
    ]


# --- find --------------------------------------------------------------------------------------


def find_people(session: Session, call: Call) -> dict[str, Any] | NeedsConfirmation:
    role_id = call.arguments["role_id"]
    with session.view() as view:
        listing = view.listing(role_id)
        _ = view.opt_out_key  # before anything is fetched
        session.require_budget()
        may_go = _unconfirmed(view.conn, listing, view.now)
        if question := _replacing(call, view.named(listing), may_go):
            return question
        seen: dict[str, Any] = {"pages": 0, "names": 0, "search": False}
        try:
            with _only_these_replaced(view.conn, may_go):
                batch = run_batch(
                    view.conn,
                    [listing.id],
                    now=view.now,
                    budget=session.budget,
                    make_tools=lambda conn, posting: _counted(session, seen, conn, posting),
                    pool=session.pool,
                )
        except OptOutCheckFailed:
            raise ToolProblem(_UNCHECKED) from None
        except sqlite3.IntegrityError:
            # The web app found other people meanwhile. They were kept, and these were not saved.
            others = _unconfirmed(view.conn, listing, view.now)
            if question := _replacing(call, view.named(listing), others):
                return question
            raise ToolProblem("This role changed meanwhile, so nobody was saved.") from None
        run = batch.runs[0]
        if run.status in ("stopped", "skipped"):
            raise ToolProblem(SPENT)
        if run.status == "failed":
            if run.error == "LookupError":
                view.listing(role_id)  # says that the role is gone
            raise ToolProblem(_NOWHERE if run.error == "NoWebSearchError" else NO_ANSWER)
        view = session.view_of(view.conn)
        # Read again: it may have its company's website now, which tells more about who opted out.
        people = view.people_result(view.listing(role_id))
        return {
            "role_id": listing.id,
            "found": {
                "company_pages_read": seen["pages"],
                "names_read_on_them": seen["names"],
                "web_search": "used" if seen["search"] else "not chosen",
                "web_searches": run.usage.searches,
                "people_shown": len(people["people"]),
                "with_an_address": sum(card["email"] is not None for card in people["people"]),
            },
            **people,
            "spending": session.spending(),
            "about_untrusted": ABOUT_UNTRUSTED,
        }


def _unconfirmed(conn: sqlite3.Connection, listing: Listing, now: Any) -> list[ListingPerson]:
    people = store.list_people(conn, listing.id, now=now)
    return [person for person in people if person.guess_status != "confirmed"]


def _replacing(call: Call, role: str, going: Sequence[ListingPerson]) -> NeedsConfirmation | None:
    if not going:
        return None
    number = "1 person" if len(going) == 1 else f"{len(going)} people"
    question = (
        f"Look for people for {role} again? This deletes the {number} saved for this role that "
        "you have not confirmed, and saves whoever is found instead, which may be nobody. Anyone "
        "you confirmed stays."
    )
    where = "the role's page in Medici: People, then Look again"
    return call.ask(question, where, [astuple(person) for person in going])


@contextmanager
def _only_these_replaced(
    conn: sqlite3.Connection, people: Sequence[ListingPerson]
) -> Iterator[None]:
    """While research runs, which takes minutes, the web app may save other people for the role.

    On this connection the database refuses to delete anyone but ``people``, so research then
    saves nothing (``sqlite3.IntegrityError``), and nobody the user was not asked about goes.
    """
    conn.execute("CREATE TEMP TABLE may_go (id INTEGER PRIMARY KEY)")
    conn.executemany("INSERT INTO may_go VALUES (?)", [(person.id,) for person in people])
    conn.commit()  # research starts its own transaction
    conn.execute(
        "CREATE TEMP TRIGGER only_these BEFORE DELETE ON main.listing_people"
        " WHEN OLD.id NOT IN (SELECT id FROM may_go)"
        " BEGIN SELECT RAISE(ABORT, 'not asked about'); END"
    )
    try:
        yield
    finally:
        conn.execute("DROP TRIGGER temp.only_these")
        conn.execute("DROP TABLE temp.may_go")


def _counted(
    session: Session, seen: dict[str, Any], conn: sqlite3.Connection, posting: Posting
) -> Tools:
    """Research's own tools, which also count what each stage found."""
    try:
        made = session.make_tools(conn, posting)
    except ModelError:
        raise ToolProblem(NOT_SET_UP) from None
    except RuntimeError:  # the opt-out key went missing since it was looked at
        raise ToolProblem(_UNCHECKED) from None
    seen["search"] = made.search is not None

    def crawl(url: str, fetcher: Fetcher) -> Sequence[Page]:
        pages = made.crawl(url, fetcher)
        seen["pages"] += len(pages)
        return pages

    return replace(made, crawl=crawl, client=_CountsNames(made.client, seen))


class _CountsNames:
    """A model client that counts the people read from pages, before Medici checks the quotes."""

    def __init__(self, inner: ModelClient, seen: dict[str, Any]) -> None:
        self._inner = inner
        self._seen = seen

    def complete_json(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        answer = self._inner.complete_json(prompt, schema)
        self._seen["names"] += len(answer.get("contacts", ()))
        return answer

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


# --- check -------------------------------------------------------------------------------------


def check_people(session: Session, call: Call) -> dict[str, Any]:
    role_id = call.arguments["role_id"]
    with session.view() as view:
        _ = view.opt_out_key
        listing = view.listing(role_id)
        people = view.people(listing)
    # No connection is open while the pages are read: that can take a while.
    domain = (normalise_domain(listing.raw.company_domain or "") or "").removeprefix("www.")
    pages: dict[str, Any] = {}
    found: dict[int | None, str] = {}
    for person in people:
        url = person.source_url
        if not person.company_confirmed or not domain or _host(url) != domain:
            found[person.id] = "cannot_be_checked"
            continue
        if url not in pages:
            pages[url] = _read(session.pool.for_domain(domain), url)
        found[person.id] = _still(person, pages[url])
    with session.view() as view:
        # Read again: someone may have opted out meanwhile.
        shown = [person for person in view.people(view.listing(role_id)) if person.id in found]
        return {
            "role_id": role_id,
            "people": [{**view.card(person), "check": found[person.id]} for person in shown],
            "what_checks_mean": _CHECKS,
            "about_untrusted": ABOUT_UNTRUSTED,
        }


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def _still(person: ListingPerson, page: Any) -> str:
    if page == "gone":
        return "gone"
    if not isinstance(page, Page):
        return "cannot_be_checked"
    there = is_valid_contact(person.name, person.excerpt, page.markdown)
    return "still_there" if there else "changed"


# --- opt out -----------------------------------------------------------------------------------


def record_opt_out(session: Session, call: Call) -> dict[str, Any] | NeedsConfirmation:
    name, company = call.arguments["name"].strip(), call.arguments["company"].strip()
    email = call.arguments.get("email", "").strip() or None
    # The checks of the web app's form. Messages never repeat what was given.
    if not has_words(name) or len(name) > _MAX_NAME:
        raise ToolProblem("Give the person's full name.")
    if not has_words(company) or len(company) > _MAX_NAME:
        raise ToolProblem("Give the company, as the role gives it.")
    if email and (len(email) > _MAX_ADDRESS or not _ADDRESS.fullmatch(email)):
        raise ToolProblem("Give a whole email address, or leave it out.")
    person = PersonKey(
        name=name, company=company, email=canonicalize_identifier(email) if email else None
    )
    with session.view() as view:
        key = view.opt_out_key
        going = _would_go(view.conn, person, key)
        # Shown, so that the user can see a wrong one: it is left out for good too.
        plain = re.sub(r"[^\w.@+-]", "", email or "")
        address = f", with the address {plain}," if email else ""
        question = (
            f"Record that {view.asked(name)} at {view.asked(company)}{address} asked to be left "
            f"out? Medici will never suggest them again, and deletes {_in_words(going)}. This "
            "cannot be undone."
        )
        where = "the Opt out page in Medici, linked at the foot of each role"
        asked = call.ask(question, where, going)
        if asked:
            return asked
        opt_out_person(view.conn, person, key=key)
    # The answer never repeats who it was.
    return {"status": "recorded", "deleted": {kind: len(rows) for kind, rows in going.items()}}


def _would_go(conn: sqlite3.Connection, person: PersonKey, key: bytes) -> dict[str, list[str]]:
    """What the opt-out deletes: it is recorded in a copy in memory, and the two are compared."""
    with closing(connect(":memory:")) as copy:
        conn.backup(copy)
        before = _held(copy)
        opt_out_person(copy, person, key=key)
        after = _held(copy)
    return {kind: sorted(before[kind] - after[kind]) for kind in before}


def _held(conn: sqlite3.Connection) -> dict[str, set[str]]:
    queries = {
        "found_for_a_role": "SELECT * FROM listing_people",
        "saved_people": "SELECT id, name, company, excerpt FROM contacts",
        "email_drafts": "SELECT * FROM listing_drafts WHERE kind = 'email'",
        "posting_texts": "SELECT id, description FROM listings WHERE description != ''",
    }
    return {
        kind: {json.dumps(tuple(row)) for row in conn.execute(query)}
        for kind, query in queries.items()
    }


def _in_words(going: dict[str, list[str]]) -> str:
    words = {
        "found_for_a_role": ("1 entry for a role", "{} entries for roles"),
        "saved_people": ("1 entry in your saved people", "{} entries in your saved people"),
        "email_drafts": ("1 email draft", "{} email drafts"),
        "posting_texts": ("the text of 1 posting", "the texts of {} postings"),
    }
    parts = [words[kind][len(rows) > 1].format(len(rows)) for kind, rows in going.items() if rows]
    if not parts:
        return "nothing, as nothing about them is saved now"
    return " and ".join(filter(None, [", ".join(parts[:-1]), parts[-1]]))
