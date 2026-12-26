"""The pipeline stages as tools an agent can call.

Each tool is a thin call into a stage module; the business rules stay there. The stage tools
(list, read, parse, fetch, extract, score) save nothing. The two research tools save people, so
``build_tools`` wraps them in the human pause (``medici.agent.pause``): they run only after a
person says yes. There is no tool that sends, emails or connects to anyone.

Every model call and web search goes through the batch budget, and every fetch through a shared
pool of fetchers, so the per-host limit and the budget cap hold for the agent too. Results are
plain JSON-ready dicts. They can name people (that is what the stages find), so they are for the
agent and the person approving; they are never logged.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from medici.agent.pause import Approver, deny_all, guarded
from medici.batch.budget import Budget, MeteredClient
from medici.batch.runner import SHARED_POOL, FetcherPool, MakeTools, run_batch
from medici.contacts import Contact, extract_contacts
from medici.email.evidence import normalise_domain
from medici.email.public_format import REPORTED_FORMATS
from medici.fetch import Page
from medici.listings import store
from medici.logging.safe import EMAIL
from medici.model import ModelClient
from medici.posting import Posting, parse_posting
from medici.research.run import Tools, posting_for, tools_from_env
from medici.scoring.score import choose_people
from medici.store.identity import PersonKey

SAVING_TOOLS = frozenset({"research_listing", "research_listings"})
_ROLE = {"recruiter": "recruiter", "team": "team member"}
MAX_LISTINGS_PER_CALL = 100
# How many listings ``list_listings`` names: what fits in one result the planner is shown.
MAX_LISTED = 20

Result = dict[str, Any]


class ToolError(Exception):
    """The call could not be done as asked. The message is safe to show the agent and to log."""


@dataclass(frozen=True, slots=True)
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]  # the JSON Schema subset ``medici.model.client`` checks
    run: Callable[[dict[str, Any]], Result]
    saves: bool = False
    # For a tool that saves: what it will save, in words, for the person asked to approve.
    describe: Callable[[dict[str, Any]], str] | None = None


def _listing_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {"listing_id": {"type": "integer"}},
        "required": ["listing_id"],
        "additionalProperties": False,
    }


@dataclass
class _Session:
    """What one agent run has read so far, per listing. Nothing here is stored."""

    conn: sqlite3.Connection
    now: datetime
    budget: Budget
    make_tools: MakeTools
    pool: FetcherPool
    client: ModelClient | None
    metered: MeteredClient | None = None
    tools: dict[int, Tools] = field(default_factory=dict)
    pages: dict[int, Sequence[Page]] = field(default_factory=dict)
    contacts: dict[int, list[Contact]] = field(default_factory=dict)

    def posting(self, listing_id: int) -> Posting:
        listing = store.get_listing(self.conn, listing_id, now=self.now)
        if listing is None:
            raise ToolError("no live listing with this id")
        return posting_for(listing.raw)

    def tools_for(self, listing_id: int) -> Tools:
        if listing_id not in self.tools:
            posting = self.posting(listing_id)
            tools = self.make_tools(self.conn, posting)
            self.tools[listing_id] = Tools(
                client=MeteredClient(tools.client, self.budget),
                search=None,  # the stage tools read the company's own site only
                fetcher=self.pool.for_domain(posting.domain),
                is_suppressed=tools.is_suppressed,
                mx_lookup=tools.mx_lookup,
                crawl=tools.crawl,
            )
        return self.tools[listing_id]

    def parse_client(self) -> ModelClient:
        if self.metered is None:
            from medici.model.config import client_from_env

            self.metered = MeteredClient(self.client or client_from_env(), self.budget)
        return self.metered


def _posting_fields(posting: Posting) -> Result:
    """The posting for the planner. A contact the posting names is a person who has not been
    checked against opt-outs, so only whether there is one is passed on, never the name."""
    fields = asdict(posting)
    fields["named_contact"] = posting.named_contact is not None
    return fields


def build_tools(
    conn: sqlite3.Connection,
    *,
    now: datetime,
    budget: Budget,
    approve: Approver = deny_all,
    make_tools: MakeTools = tools_from_env,
    pool: FetcherPool | None = None,
    client: ModelClient | None = None,
) -> dict[str, Tool]:
    """The tools, by name. The research tools are already behind ``approve``.

    ``make_tools`` builds a listing's research tools, as the batch does; ``client`` is the model
    used to parse pasted posting text (by default the configured one, made when first needed).
    """
    session = _Session(conn, now, budget, make_tools, pool or SHARED_POOL, client)
    tools = [
        _list_listings(session),
        _read_listing(session),
        _parse(session),
        _fetch(session),
        _extract(session),
        _score(session),
        _research_one(session),
        _research_many(session),
    ]
    return {tool.name: guarded(tool, approve) for tool in tools}


def _list_listings(session: _Session) -> Tool:
    def run(_args: dict[str, Any]) -> Result:
        live = store.list_live(session.conn, now=session.now)
        newest = [
            {
                "listing_id": listing.id,
                "title": _short(listing.raw.title),
                "company": _short(listing.raw.company),
                "people_saved": len(store.list_people(session.conn, listing.id, now=session.now)),
            }
            for listing in live[:MAX_LISTED]
        ]
        return {"live": len(live), "newest": newest}

    return Tool(
        name="list_listings",
        description=f"The {MAX_LISTED} newest live listings: id, title, company and how many "
        "people are saved for each. Use it to find a listing's id. No model call.",
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
        run=run,
    )


def _read_listing(session: _Session) -> Tool:
    return Tool(
        name="read_listing",
        description="Read a saved listing's company, domain, title and team text. No model call.",
        input_schema=_listing_schema(),
        run=lambda args: _posting_fields(session.posting(args["listing_id"])),
    )


def _parse(session: _Session) -> Tool:
    return Tool(
        name="parse_posting",
        description="Read company, domain, title, team text and any named contact from pasted "
        "posting text. Uses the model.",
        input_schema={
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
            "additionalProperties": False,
        },
        run=lambda args: _posting_fields(parse_posting(args["text"], session.parse_client())),
    )


def _fetch(session: _Session) -> Tool:
    def run(args: dict[str, Any]) -> Result:
        listing_id = args["listing_id"]
        posting = session.posting(listing_id)
        if not posting.domain:
            raise ToolError("the listing gives no company web domain")
        tools = session.tools_for(listing_id)
        try:
            pages = list(tools.crawl(f"https://{posting.domain}/", tools.fetcher))
        except (OSError, ValueError) as exc:
            raise ToolError(f"the site could not be read ({type(exc).__name__})") from None
        session.pages[listing_id] = pages
        session.contacts.pop(listing_id, None)
        return {"pages": [{"url": p.url, "characters": len(p.markdown)} for p in pages]}

    return Tool(
        name="fetch_site",
        description="Read the listing's company site: its team, about, careers, blog and press "
        "pages, within robots.txt and one request per second per host. Returns the addresses.",
        input_schema=_listing_schema(),
        run=run,
    )


# Letters that are not a plain letter plus an accent, and the longer way some are written.
_PLAIN = str.maketrans({"ø": "o", "ß": "ss", "æ": "ae", "œ": "oe", "ł": "l", "đ": "d"})
_WRITTEN_OUT = _PLAIN | str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "å": "aa", "ø": "oe"})


def _spellings(name: str) -> set[tuple[str, str]]:
    """The first and last names an address could be built from, in plain letters: "Jörg" as jorg
    and joerg, "de Souza" as souza and desouza, hyphens kept and dropped."""
    found = set()
    for table in (_PLAIN, _WRITTEN_OUT):
        text = unicodedata.normalize("NFC", name).lower().translate(table)
        letters = re.sub(r"[^a-z\s-]", "", unicodedata.normalize("NFKD", text))
        words = [word for part in letters.split() if (word := part.strip("-"))]
        if len(words) < 2:
            continue
        for last in (words[-1], "".join(words[1:])):
            found.add((words[0], last))
            found.add((words[0].replace("-", ""), last.replace("-", "")))
    return found


def _likely_addresses(name: str, domain: str | None) -> set[str]:
    """Every address the formats Medici knows would give this name. Only for opt-out checks:
    these are never shown or stored."""
    host = normalise_domain(domain or "")
    if host is None:
        return set()
    return {
        f"{form.format(first=first, last=last, f=first[0], l=last[0])}@{at}"
        for first, last in _spellings(name)
        for form in REPORTED_FORMATS
        for at in {host, host.removeprefix("www.")}
    }


def _opted_out(
    contact: Contact, posting: Posting, is_suppressed: Callable[[PersonKey], bool]
) -> bool:
    """Whether this person opted out, by name or by email alone.

    Someone who gave only an address is known here only by its fingerprint, so the addresses
    beside the name and the ones the usual formats would give it are checked too. That can also
    leave out a colleague who shares the address's name, which is the safe way to be wrong. An
    address in no usual format, and not beside the name, cannot be linked to the person.
    """
    beside = set(EMAIL.findall(f"{contact.role_text} {contact.excerpt}"))
    emails = sorted(beside | _likely_addresses(contact.name, posting.domain))
    company = posting.company or ""
    return any(
        is_suppressed(PersonKey(name=contact.name, company=company, email=email))
        for email in [None, *emails]
    )


def _extract(session: _Session) -> Tool:
    def run(args: dict[str, Any]) -> Result:
        listing_id = args["listing_id"]
        if listing_id not in session.pages:
            raise ToolError("fetch the site first")
        tools = session.tools_for(listing_id)
        posting = session.posting(listing_id)
        found = [
            contact
            for page in session.pages[listing_id]
            for contact in extract_contacts(page, tools.client)
            # Opted-out people never reach the agent. A failed check raises and shows nobody.
            if not _opted_out(contact, posting, tools.is_suppressed)
        ]
        session.contacts[listing_id] = found
        # Counts only: the planner never sees everyone a page names. ``score_contacts`` shows the
        # at most three people chosen, with their sources.
        return {"contacts": len(found), "pages": len(session.pages[listing_id])}

    return Tool(
        name="extract_contacts",
        description="Find the people the fetched pages name, leaving out anyone who opted out. "
        "Returns how many were found; score_contacts then chooses among them. Uses the model.",
        input_schema=_listing_schema(),
        run=run,
    )


def _score(session: _Session) -> Tool:
    def run(args: dict[str, Any]) -> Result:
        listing_id = args["listing_id"]
        if listing_id not in session.contacts:
            raise ToolError("extract the contacts first")
        posting = session.posting(listing_id)
        check = session.tools_for(listing_id).is_suppressed

        def suppressed(contact: Contact) -> bool:
            return _opted_out(contact, posting, check)

        chosen = choose_people(posting, session.contacts[listing_id], is_suppressed=suppressed)
        return {
            "people": [
                {
                    **asdict(scored.contact),
                    # A guess from the role text, never a fact: say so wherever it is shown.
                    "label": f"suspected {_ROLE[scored.label]}",
                    "confidence": scored.confidence,
                }
                for scored in chosen
            ]
        }

    return Tool(
        name="score_contacts",
        description="Choose at most one suspected recruiter and two suspected team members from "
        "the extracted contacts, leaving out anyone who opted out. Labels are guesses from role "
        "text, not facts. Saves nothing.",
        input_schema=_listing_schema(),
        run=run,
    )


# A title or company is written by whoever wrote the listing: kept short in the approval text.
MAX_NAME_CHARS = 80


def _short(text: str) -> str:
    return text if len(text) <= MAX_NAME_CHARS else text[: MAX_NAME_CHARS - 1] + "…"


def _named(session: _Session, listing_id: int, *, strict: bool = False) -> str:
    """A listing as the person approving knows it: id, title and company. Never a person.

    ``strict`` refuses a listing that is gone; otherwise it is named as gone and the batch
    records it as failed.
    """
    try:
        posting = session.posting(listing_id)
    except ToolError:
        if strict:
            raise
        return f"{listing_id}: no live listing"
    title, company = posting.title or "untitled", posting.company or "an unnamed company"
    return f"{listing_id}: {_short(title)} at {_short(company)}"


def _left(session: _Session) -> str:
    """What is left of the budget. Raises first when nothing is, so nobody is asked in vain."""
    if session.budget.remaining <= 0:
        raise ToolError("the budget is spent")
    return format(session.budget.remaining, "f")


def _research_one(session: _Session) -> Tool:
    def run(args: dict[str, Any]) -> Result:
        result = run_batch(
            session.conn,
            [args["listing_id"]],
            now=session.now,
            budget=session.budget,
            make_tools=session.make_tools,
            pool=session.pool,
        )
        only = result.runs[0]
        return {"status": only.status, "people": only.people, "error": only.error}

    return Tool(
        name="research_listing",
        description="Research one listing in full (site, web search, email guesses, opt-out "
        "checks) and save at most three people for it. Asks a person first.",
        input_schema=_listing_schema(),
        run=run,
        saves=True,
        describe=lambda args: (
            f"Research listing {_named(session, args['listing_id'], strict=True)} and save at "
            "most three people for it (a suspected recruiter and two suspected team members), "
            "each with an unverified email guess, in place of any it has that you have not "
            f"confirmed. Budget left: ${_left(session)}."
        ),
    )


def _research_many(session: _Session) -> Tool:
    def listing_ids(args: dict[str, Any]) -> list[int]:
        ids = list(dict.fromkeys(args["listing_ids"]))
        if len(ids) > MAX_LISTINGS_PER_CALL:
            raise ToolError(f"at most {MAX_LISTINGS_PER_CALL} listings per call")
        return ids

    def run(args: dict[str, Any]) -> Result:
        ids = listing_ids(args)
        result = run_batch(
            session.conn,
            ids,
            now=session.now,
            budget=session.budget,
            make_tools=session.make_tools,
            pool=session.pool,
        )
        counts: Mapping[str, int] = {
            status: result.count(status) for status in ("done", "failed", "stopped", "skipped")
        }
        return {
            **counts,
            "stopped_because": result.stopped,
            "people": sum(run.people for run in result.runs),
        }

    def describe(args: dict[str, Any]) -> str:
        # Checked here too, so a call that cannot run is refused before anyone is asked.
        ids = listing_ids(args)
        named = "; ".join(_named(session, listing_id) for listing_id in ids)
        return (
            f"Research {len(ids)} listings ({named}) and save at most three people for each "
            "(suspected recruiters and team members, with unverified email guesses), in place "
            f"of any they have that you have not confirmed. Budget left: ${_left(session)}."
        )

    return Tool(
        name="research_listings",
        description="Research many listings in turn, as a batch within the budget, and save at "
        "most three people for each. Asks a person first, once for the whole list.",
        input_schema={
            "type": "object",
            "properties": {
                "listing_ids": {"type": "array", "items": {"type": "integer"}, "minItems": 1}
            },
            "required": ["listing_ids"],
            "additionalProperties": False,
        },
        run=run,
        saves=True,
        describe=describe,
    )
