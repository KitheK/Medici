"""List roles, open one, add one."""

from __future__ import annotations

from typing import Any

from medici.batch.budget import BudgetExhausted
from medici.listings import store
from medici.listings.models import Listing, RawListing, listing_key
from medici.model.client import ModelError
from medici.posting import parse_posting
from medici.tools.base import ROLE_ID, Call, Tool, ToolProblem, number, schema, text
from medici.tools.registry import Session, tool
from medici.tools.view import ABOUT_UNTRUSTED, LEFT_OUT, web_address

MAX_ROLES = 20
_MAX_PLACES = 100
# As the web app's form allows.
_LIMITS = {"company": 200, "title": 300, "text": 60_000}
_MAX_PLACE = 20_000


def tools(session: Session) -> list[Tool]:
    return [
        tool(
            session,
            list_roles,
            name="list_roles",
            title="List roles",
            description=f"The open roles saved in Medici, newest first, at most {MAX_ROLES} at a "
            "time: number, company, title, places, days left and how many people are saved.",
            input_schema=schema(
                {},
                {
                    "search": text("Words that must be in the company, title or places."),
                    "limit": number(f"How many roles, up to {MAX_ROLES}."),
                },
            ),
            effects=("read",),
            alone=False,
        ),
        tool(
            session,
            open_role,
            name="open_role",
            title="Open a role",
            description="One role: its posting, the days left, and the people found for it (at "
            "most 3), each with the page and the exact quote that names them. An email address "
            "is a guess and always unverified.",
            input_schema=schema({"role_id": ROLE_ID}),
            effects=("read",),
            alone=False,
        ),
        tool(
            session,
            add_job,
            name="add_job",
            title="Add a job",
            description="Save a job posting the user gave as a role in Medici, for 14 days. "
            "Needs the posting's link. A missing company or title is read from the text with "
            "the user's AI provider. Applies to nothing.",
            input_schema=schema(
                {"url": text("The link to the posting, starting with https://")},
                {
                    "company": text("The company."),
                    "title": text("The job title."),
                    "places": {"type": "array", "items": {"type": "string"}},
                    "text": text("The posting's own text, word for word."),
                },
            ),
            effects=("save", "spend"),
        ),
    ]


def list_roles(session: Session, call: Call) -> dict[str, Any]:
    words = call.arguments.get("search", "").casefold().split()
    limit = min(max(call.arguments.get("limit", MAX_ROLES), 1), MAX_ROLES)
    with session.view() as view:
        live = store.list_live(view.conn, now=view.now)
        found = [listing for listing in live if _matches(listing, words)]
        return {
            "open_roles": len(live),
            "matching": len(found),
            "roles": [view.role(listing) for listing in found[:limit]],
            "about_untrusted": ABOUT_UNTRUSTED,
        }


def _matches(listing: Listing, words: list[str]) -> bool:
    raw = listing.raw
    within = " ".join((raw.company, raw.title, *raw.locations)).casefold()
    return all(word in within for word in words)


def open_role(session: Session, call: Call) -> dict[str, Any]:
    with session.view() as view:
        listing = view.listing(call.arguments["role_id"])
        role, posting = view.role(listing), view.posting(listing)
        role["untrusted"]["posting"] = posting["text"]
        drafts = {
            kind: store.get_draft(view.conn, listing.id, kind, now=view.now) is not None
            for kind in ("email", "resume")
        }
        return {
            "role": role,
            "posting_note": posting["note"],
            **view.people_result(listing),
            "has_draft": drafts,
            "about_untrusted": ABOUT_UNTRUSTED,
        }


def add_job(session: Session, call: Call) -> dict[str, Any]:
    job = {key: call.arguments.get(key, "").strip() for key in _LIMITS}
    for key, limit in _LIMITS.items():
        if len(job[key]) > limit:
            raise ToolProblem(f"The {key} is too long: up to {limit} characters.")
    places = [place.strip() for place in call.arguments.get("places", [])]
    if len(places) > _MAX_PLACES or any(len(place) > _MAX_PLACE for place in places):
        raise ToolProblem("There are too many places, or one is too long.")
    url = web_address(call.arguments["url"])
    if url is None:
        raise ToolProblem("The link must be a full address that starts with https://")
    domain = _fill_from_text(session, job)
    for key in ("company", "title"):
        if not job[key]:
            raise ToolProblem(f"The {key} is missing. Ask the user for it.")
    raw = RawListing(
        source="pasted",
        company=job["company"],
        title=job["title"],
        url=url,
        locations=tuple(filter(None, places)),
        posted_at=None,
        company_domain=domain,
        description=job["text"] or None,
    )
    with session.view() as view:
        report = store.add_listings(view.conn, [raw], now=view.now)
        key = listing_key(url)
        live = store.list_live(view.conn, now=view.now)
        listing = next((row for row in live if listing_key(row.raw.url) == key), None)
        if listing is None:
            raise ToolProblem("This job was here before and its 14 days are over.")
        return {
            "status": "added" if report.added else "already_there",
            "role": view.role(listing),
            "text_note": LEFT_OUT if listing.description_left_out else None,
            "about_untrusted": ABOUT_UNTRUSTED,
        }


def _fill_from_text(session: Session, job: dict[str, str]) -> str | None:
    """Read a missing company or title from the text. Returns the company's domain."""
    if not job["text"] or (job["company"] and job["title"]):
        return None
    try:
        posting = parse_posting(job["text"], session.model())
    except (ModelError, ToolProblem):
        return None  # the user is asked for what is missing instead
    except BudgetExhausted:
        raise ToolProblem(
            "The company or the title is missing, and the spending limit is used up, so Medici "
            "cannot read it from the text. Ask the user for it."
        ) from None
    job["company"] = job["company"] or posting.company or ""
    job["title"] = job["title"] or posting.title or ""
    return posting.domain
