"""Research one listing: read the company's site, search the web, choose people, guess, save.

Runs when the user opens a listing (``POST /api/listings/{id}/research``), or asks for it in the
terminal (``medici.batch``, ``medici.agent``). It never runs by itself.
Opt-outs are checked twice: when people are chosen, and again for each person, with their guessed
address, just before anything is stored. A failed check stores nobody.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from http.client import HTTPException

from medici.contacts import Contact, extract_contacts
from medici.crawl.crawler import crawl
from medici.discovery.formats import find_formats
from medici.discovery.people import doubted, find_people, suggestable
from medici.discovery.search import SearchAnswer, SearchClient
from medici.email.infer import NoGuess
from medici.email.label import EmailGuess
from medici.email.public_format import FormatReport, PublicFormatGuess, guess_with_reports
from medici.fetch import DomainRefused, Fetcher, NotAllowed, Page, company_fetcher
from medici.fetch.allowlist import company_host
from medici.fetch.fetcher import ResponseTooLarge, TooManyRedirects
from medici.listings import store
from medici.listings.models import ListingPerson, RawListing
from medici.model import ModelClient, ModelError
from medici.model.providers import IN_APP, PROVIDERS
from medici.posting import Posting
from medici.research.optouts import opted_out
from medici.research.website import with_website
from medici.scoring.score import ScoredContact, choose_people
from medici.store.identity import PersonKey

NO_DOMAIN = "The listing gives no company web domain, so Medici does not guess an address."
ADD_SEARCH = (
    "No web search is chosen. Add an"
    f" {' or '.join(PROVIDERS[name].label for name in IN_APP if PROVIDERS[name].search)} key to"
    " search the web, and choose it under Keys in your profile."
)
# Enough of the posting for the search and the scoring to match the team's work and tools.
TEAM_TEXT_LIMIT = 2000


class NoWebSearchError(ModelError):
    """There is nowhere to look: no web search was chosen, and no company site to read.

    The message is for the user.
    """

    def __init__(self) -> None:
        super().__init__(f"This role gives no company website that Medici can read. {ADD_SEARCH}")


class WebSearchError(ModelError):
    """The search client gave up. Its message holds no key, question or answer: show it."""


@dataclass(frozen=True, slots=True)
class _Search:
    """The search client, with its failures told apart from those of the model that reads."""

    inner: SearchClient

    def search(self, prompt: str, *, max_searches: int) -> SearchAnswer:
        try:
            return self.inner.search(prompt, max_searches=max_searches)
        except ModelError as error:
            raise WebSearchError(str(error)) from None


@dataclass(frozen=True, slots=True)
class Tools:
    """What research uses. Tests pass fakes; ``tools_from_env`` builds the real ones."""

    client: ModelClient  # reads people from the company's pages
    search: SearchClient | None  # one per listing (it allows five searches); None: no web search
    fetcher: Fetcher
    is_suppressed: Callable[[PersonKey], bool]  # errors are not caught: a failed check stops all
    mx_lookup: Callable[[str], bool | None]
    crawl: Callable[[str, Fetcher], Sequence[Page]] = crawl


def posting_for(raw: RawListing) -> Posting:
    """The listing as the people stages read it. No model call: the listing has the fields."""
    description = (raw.description or "").strip()
    return Posting(
        company=raw.company,
        domain=raw.company_domain,
        title=raw.title,
        team_text=description[:TEAM_TEXT_LIMIT] or None,
        named_contact=None,
    )


def _fetcher_for(domain: str | None) -> Fetcher:
    """The company's fetcher, or one that reads no company site when there is no domain or it is
    refused: the posting is untrusted, and web search may still find people."""
    if domain:
        try:
            return company_fetcher(domain)
        except DomainRefused:
            pass
    return Fetcher()


def tools_from_env(conn: sqlite3.Connection, posting: Posting) -> Tools:
    """The real tools. Raises before anything is fetched when the model or the opt-out key is
    missing, so research never runs without the opt-out check."""
    from medici.discovery.choose import search_from_env
    from medici.email.mx import lookup_mx
    from medici.model.config import client_from_env
    from medici.optout.service import is_person_suppressed
    from medici.store.suppression import suppression_key_from_env

    key = suppression_key_from_env()
    return Tools(
        client=client_from_env(),
        search=search_from_env(),
        fetcher=_fetcher_for(posting.domain),
        is_suppressed=lambda person: is_person_suppressed(conn, person, key=key),
        mx_lookup=lookup_mx,
    )


def research_listing(
    conn: sqlite3.Connection,
    listing_id: int,
    *,
    now: datetime,
    tools: Tools | None = None,
) -> list[ListingPerson]:
    """Find, choose and save at most one recruiter and two team members for one live listing.

    With its own tools it first finds the company's website for a listing that has none. Whoever
    brings ``tools`` does that before, because their fetcher belongs to one site.

    Raises ``LookupError`` when the listing is gone, and ``NoWebSearchError`` when there is
    nowhere to look, both before anyone is changed, and ``WebSearchError`` when the search fails.
    People the user confirmed are kept by the
    store. Returns the listing's people as saved.
    """
    listing = store.get_listing(conn, listing_id, now=now)
    if listing is None:
        raise LookupError("no live listing with this id")
    posting = posting_for(listing.raw)
    if tools is None:
        tools = tools_from_env(conn, posting)  # first: a missing key stops all, and asks nobody
        posting = posting_for(with_website(conn, listing, now=now).raw)
        tools = replace(tools, fetcher=_fetcher_for(posting.domain))
    if tools.search is None and not _has_site(posting.domain):
        raise NoWebSearchError
    search = _Search(tools.search) if tools.search is not None else None
    company = posting.company or ""

    def suppressed(contact: Contact) -> bool:
        return opted_out(contact, posting, tools.is_suppressed)

    pages = _site_pages(posting, tools)
    on_site = [contact for page in pages for contact in extract_contacts(page, tools.client)]
    found = find_people(posting, search) if search is not None else []
    chosen = choose_people(
        posting,
        on_site,
        is_suppressed=suppressed,
        search_contacts=suggestable(found),
        doubted=doubted(found),
    )
    reports = _Reports(posting, search)
    people = [_person(scored, posting, pages, on_site, reports, tools) for scored in chosen]
    # Checked again with the address that was guessed, whatever its format.
    people = [
        person
        for person in people
        if not tools.is_suppressed(PersonKey(name=person.name, company=company, email=person.email))
    ]
    store.save_people(conn, listing_id, people, now=now)
    return store.list_people(conn, listing_id, now=now)


def _has_site(domain: str | None) -> bool:
    try:
        return bool(domain and company_host(domain))
    except DomainRefused:
        return False


def _site_pages(posting: Posting, tools: Tools) -> Sequence[Page]:
    """The company's own pages, or none when there is no domain or the site cannot be read.

    A site that cannot be read, or whose name is refused, is not an error: web search may still
    find people. The name is tidied first: it may have been copied with its full stop.
    """
    if not posting.domain:
        return []
    try:
        return tools.crawl(f"https://{company_host(posting.domain)}/", tools.fetcher)
    except (NotAllowed, OSError, HTTPException, ResponseTooLarge, TooManyRedirects, ValueError):
        return []


class _Reports:
    """Publicly reported email formats, searched for at most once per listing and only if needed."""

    def __init__(self, posting: Posting, search: SearchClient | None) -> None:
        self._posting = posting
        self._search = search
        self._found: Sequence[FormatReport] | None = None

    def __call__(self) -> Sequence[FormatReport]:
        if self._found is None:
            company, domain = self._posting.company, self._posting.domain
            if self._search is None or not company or not domain:
                self._found = ()
            else:
                self._found = find_formats(company, domain, self._search)
        return self._found


def _person(
    scored: ScoredContact,
    posting: Posting,
    pages: Sequence[Page],
    on_site: Sequence[Contact],
    reports: _Reports,
    tools: Tools,
) -> ListingPerson:
    contact = scored.contact
    email: str | None = None
    alternate: str | None = None
    sources: tuple[str, ...] = ()
    reason: str | None = NO_DOMAIN
    if posting.domain:
        guess = guess_with_reports(
            contact.name, posting.domain, pages, reports, mx_lookup=tools.mx_lookup
        )
        if isinstance(guess, NoGuess):
            reason = guess.reason
        else:
            # Both kinds are labelled "unverified" by construction; the store keeps them so.
            assert isinstance(guess, EmailGuess | PublicFormatGuess)
            email, sources, reason = guess.address, guess.evidence_urls, None
            alternate = guess.alternate if isinstance(guess, PublicFormatGuess) else None
    return ListingPerson(
        id=None,
        name=contact.name,
        role_text=contact.role_text,
        label=scored.label,
        confidence=scored.confidence,
        source_url=contact.source_url,
        excerpt=contact.excerpt,
        company_confirmed=contact in on_site,
        email=email,
        email_alternate=alternate,
        email_sources=sources,
        no_guess_reason=reason,
    )
