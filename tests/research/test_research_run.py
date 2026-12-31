"""Research one listing, end to end, with fakes for the site, the model, search and MX.

The company, people, pages and directories are invented. The case follows the shape of a real
co-op posting (a device maker's software co-op): the site names nobody, web search finds two HR
people, three developers and one who left, and a directory reports the email format.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from medici.discovery import Citation, SearchAnswer
from medici.fetch import Page
from medici.listings.models import RawListing
from medici.listings.store import add_listings, init_listings, list_live, list_people
from medici.model.client import ModelError
from medici.model.fake import FakeModelClient
from medici.optout.service import PersonKey, is_person_suppressed, opt_out
from medici.research.run import (
    NO_DOMAIN,
    NoWebSearchError,
    Tools,
    WebSearchError,
    posting_for,
    research_listing,
)
from medici.store.db import connect, init_schema

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
KEY = b"test-only-suppression-key-32-bytes-min!!"
COMPANY = "Brightwater Sonics"
DOMAIN = "brightwater.example.test"

LISTING = RawListing(
    source="pasted",
    company=COMPANY,
    title="Software Development Co-op",
    url="https://jobs.example.test/brightwater/software-development-coop",
    locations=("Vancouver, BC",),
    posted_at=NOW - timedelta(days=1),
    company_domain=DOMAIN,
    description=(
        "Join the embedded software team building handheld ultrasound devices. "
        "You will write C++ and Python, test firmware and improve our build tools."
    ),
)


def _source(slug: str, title: str, text: str) -> tuple[str, str, str]:
    return (f"https://profiles.example.test/in/{slug}", title, text)


TAMSIN = _source(
    "tamsin-rook",
    f"Tamsin Rook - {COMPANY} | Profiles",
    f"Tamsin Rook. Talent Acquisition Specialist at {COMPANY}. Vancouver, British Columbia",
)
ODILE = _source(
    "odile-marsh",
    f"Odile Marsh - HR Manager - {COMPANY} | Profiles",
    f"Odile Marsh - HR Manager at {COMPANY}. People, payroll and hiring.",
)
PERRIN = _source(
    "perrin-hale",
    f"Perrin Hale - {COMPANY} | Profiles",
    f"Perrin Hale - Embedded Software Developer (C++, Python) at {COMPANY}",
)
LIOR = _source(
    "lior-banks",
    f"Lior Banks - {COMPANY} | Profiles",
    f"Lior Banks - Firmware Engineer, embedded C++ and test tools at {COMPANY}",
)
WYNN = _source(
    "wynn-calder",
    f"Wynn Calder - {COMPANY} | Profiles",
    f"Wynn Calder - Software Developer (Python) at {COMPANY}",
)
ASHA = _source(
    "asha-penn",
    "Asha Penn - Profiles",
    f"Asha Penn, Software Engineer. After four years at {COMPANY}, today was my last day.",
)
PEOPLE_TEXT = """\
PERSON | Tamsin Rook | Talent Acquisition Specialist | CURRENT
PERSON | Odile Marsh | HR Manager | CURRENT
PERSON | Perrin Hale | Embedded Software Developer (C++, Python) | CURRENT
PERSON | Lior Banks | Firmware Engineer | CURRENT
PERSON | Wynn Calder | Software Developer (Python) | CURRENT
PERSON | Asha Penn | Software Engineer | LEFT
"""
FORMATS = (
    f"https://directory.example.test/{DOMAIN}/email-format",
    f"{COMPANY} Email Format",
    f"The most common {COMPANY} email format is [first].[last] (ex. jane.doe@{DOMAIN}), "
    "which is being used by 91% of work addresses.",
)


def _answer(text: str, *sources: tuple[str, str, str]) -> SearchAnswer:
    citations = tuple(Citation(url=u, title=t, cited_text=c) for u, t, c in sources)
    return SearchAnswer(text=text, citations=citations, searches=1)


class FakeSearch:
    """Answers the people search and the format search; records each prompt."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def search(self, prompt: str, *, max_searches: int) -> SearchAnswer:
        self.prompts.append(prompt)
        if "email address formats" in prompt:
            return _answer(f"One directory reports {FORMATS[2]}", FORMATS)
        return _answer(PEOPLE_TEXT, TAMSIN, ODILE, PERRIN, LIOR, WYNN, ASHA)


class NoFormats(FakeSearch):
    """Finds the people, but no public report of the company's email format."""

    def search(self, prompt: str, *, max_searches: int) -> SearchAnswer:
        if "email address formats" in prompt:
            return _answer("Nothing was found.")
        return super().search(prompt, max_searches=max_searches)


class FakeFetcher:
    """Never used directly: the fake crawl below stands in for the site."""


def _site(pages):
    calls: list[str] = []

    def crawl(start_url, _fetcher):
        calls.append(start_url)
        return pages

    return crawl, calls


@pytest.fixture
def conn():
    connection = connect(":memory:")
    init_schema(connection)
    init_listings(connection)
    yield connection
    connection.close()


@pytest.fixture
def listing_id(conn):
    add_listings(conn, [LISTING], now=NOW)
    return list_live(conn, now=NOW)[0].id


def _tools(conn, *, search=None, pages=(), site_people=(), mx=True, checks=None):
    crawl, calls = _site(list(pages))
    client = FakeModelClient([{"contacts": list(site_people)} for _ in pages])

    def is_suppressed(person: PersonKey) -> bool:
        if checks is not None:
            checks.append(person)
        return is_person_suppressed(conn, person, key=KEY)

    tools = Tools(
        client=client,
        search=search if search is not None else FakeSearch(),
        fetcher=FakeFetcher(),
        is_suppressed=is_suppressed,
        mx_lookup=lambda _host: mx,
        crawl=crawl,
    )
    return tools, calls


CAREERS = Page(
    markdown="# Careers\nWe build handheld ultrasound devices. See open roles below.",
    url=f"https://{DOMAIN}/careers",
    fetched_at=0.0,
)


def test_the_clarius_style_case_gives_one_recruiter_two_team_members_and_a_guess_each(
    conn, listing_id
):
    tools, crawled = _tools(conn, pages=[CAREERS])
    people = research_listing(conn, listing_id, now=NOW, tools=tools)

    assert crawled == [f"https://{DOMAIN}/"]
    assert [p.label for p in people].count("recruiter") == 1
    assert [p.label for p in people].count("team") == 2
    names = {p.name for p in people}
    assert "Tamsin Rook" in names  # the talent person beats the HR manager
    assert "Asha Penn" not in names  # left the company
    for person in people:
        assert person.email == ".".join(person.name.lower().split()) + f"@{DOMAIN}"
        assert person.email_sources == (FORMATS[0],)
        assert person.guess_status == "unconfirmed"  # an unverified guess until the user says
        assert person.no_guess_reason is None
        assert person.company_confirmed is False  # found by search, not on the company's site
        assert person.confidence != "high"  # search alone is never high confidence
        assert person.source_url.startswith("https://profiles.example.test/")
        assert person.excerpt in {s[2] for s in (TAMSIN, ODILE, PERRIN, LIOR, WYNN)}
    assert list_people(conn, listing_id, now=NOW) == people


def test_the_formats_are_searched_for_once_for_the_whole_listing(conn, listing_id):
    search = FakeSearch()
    tools, _ = _tools(conn, search=search)
    research_listing(conn, listing_id, now=NOW, tools=tools)
    assert sum("email address formats" in p for p in search.prompts) == 1
    assert len(search.prompts) == 2


def test_someone_on_the_company_site_is_confirmed_and_preferred(conn, listing_id):
    team = Page(
        markdown="## Our team\nPerrin Hale, Embedded Software Developer, C++ and Python.",
        url=f"https://{DOMAIN}/team",
        fetched_at=0.0,
    )
    row = {
        "name": "Perrin Hale",
        "role_text": "Embedded Software Developer",
        "excerpt": "Perrin Hale, Embedded Software Developer, C++ and Python.",
    }
    tools, _ = _tools(conn, pages=[team], site_people=[row])
    people = research_listing(conn, listing_id, now=NOW, tools=tools)
    perrin = next(p for p in people if p.name == "Perrin Hale")
    assert perrin.company_confirmed is True
    assert perrin.source_url == f"https://{DOMAIN}/team"


def test_opted_out_people_never_appear_and_never_reach_the_store(conn, listing_id):
    opt_out(conn, "Tamsin Rook", company=COMPANY, key=KEY)
    opt_out(conn, f"perrin.hale@{DOMAIN}", key=KEY)  # by address only
    tools, _ = _tools(conn)
    people = research_listing(conn, listing_id, now=NOW, tools=tools)

    names = {p.name for p in people}
    assert "Tamsin Rook" not in names
    assert "Perrin Hale" not in names
    assert [p.label for p in people].count("recruiter") == 1  # the next recruiter fills the place
    stored = conn.execute("SELECT name, excerpt, source_url FROM listing_people").fetchall()
    text = " ".join(str(value) for row in stored for value in row)
    for gone in ("Tamsin", "Rook", "Perrin", "Hale", "tamsin-rook", "perrin-hale"):
        assert gone not in text


def test_every_stored_person_was_checked_with_their_address(conn, listing_id):
    checks: list[PersonKey] = []
    tools, _ = _tools(conn, checks=checks)
    people = research_listing(conn, listing_id, now=NOW, tools=tools)
    with_email = {(c.name, c.email) for c in checks if c.email}
    assert people and {(p.name, p.email) for p in people} <= with_email
    for person in people:  # and with those that they may have opted out by, shown or not
        first, last = person.name.lower().split()
        for usual in (f"{first}.{last}", f"{first[0]}{last}", first):
            assert (person.name, f"{usual}@{DOMAIN}") in with_email
    assert all(c.company == COMPANY for c in checks)


@pytest.mark.privacy
@pytest.mark.parametrize("address", ["perrin.hale", "phale", "perrin"])
def test_who_opted_out_by_email_alone_is_left_out_without_a_guess_too(
    conn, listing_id, address, caplog
):
    opt_out(conn, f"{address}@{DOMAIN}", key=KEY)
    tools, _ = _tools(conn, search=NoFormats())
    people = research_listing(conn, listing_id, now=NOW, tools=tools)
    assert [person.email for person in people] == [None] * 3  # the next one takes the place
    assert "Perrin Hale" not in {person.name for person in people}
    held = [tuple(row) for row in conn.execute("SELECT * FROM listing_people")]
    assert "errin" not in f"{held}{caplog.text}" and f"@{DOMAIN}" not in f"{held}{caplog.text}"


@pytest.mark.privacy
def test_an_address_in_an_unusual_form_counts_when_it_stands_beside_the_name(conn, listing_id):
    beside = "team77@mail.example.test"
    line = f"Wren Ashby, Embedded Software Engineer, {beside}"
    page = Page(markdown=line, url=f"https://{DOMAIN}/team", fetched_at=0.0)
    found = {"name": "Wren Ashby", "role_text": "Embedded Software Engineer", "excerpt": line}

    def names() -> set[str]:
        tools, _ = _tools(conn, pages=[page], site_people=[found])
        return {p.name for p in research_listing(conn, listing_id, now=NOW, tools=tools)}

    assert "Wren Ashby" in names()
    opt_out(conn, beside, key=KEY)
    assert "Wren Ashby" not in names()


@pytest.mark.privacy
def test_a_website_that_was_only_just_found_counts_as_well(conn, monkeypatch):
    opt_out(conn, f"perrin.hale@{DOMAIN}", key=KEY)
    add_listings(conn, [RawListing(**{**_fields(LISTING), "company_domain": None})], now=NOW)
    listing_id = list_live(conn, now=NOW)[0].id
    monkeypatch.setattr("medici.research.website.find_website", lambda _raw: DOMAIN)
    monkeypatch.setattr(
        "medici.research.run.tools_from_env",
        lambda conn, _posting: _tools(conn, search=NoFormats())[0],
    )
    people = research_listing(conn, listing_id, now=NOW)
    assert len(people) == 3 and "Perrin Hale" not in {person.name for person in people}


def test_a_failed_opt_out_check_stores_nobody(conn, listing_id):
    def broken(_person: PersonKey) -> bool:
        raise RuntimeError("suppression list unavailable")

    tools, _ = _tools(conn)
    tools = Tools(
        client=tools.client,
        search=tools.search,
        fetcher=tools.fetcher,
        is_suppressed=broken,
        mx_lookup=tools.mx_lookup,
        crawl=tools.crawl,
    )
    with pytest.raises(RuntimeError):
        research_listing(conn, listing_id, now=NOW, tools=tools)
    assert conn.execute("SELECT COUNT(*) FROM listing_people").fetchone()[0] == 0


def test_a_site_that_cannot_be_read_still_lets_search_find_people(conn, listing_id):
    def refused(_url, _fetcher):
        raise OSError("connection refused")

    tools, _ = _tools(conn)
    tools = Tools(
        client=tools.client,
        search=tools.search,
        fetcher=tools.fetcher,
        is_suppressed=tools.is_suppressed,
        mx_lookup=tools.mx_lookup,
        crawl=refused,
    )
    people = research_listing(conn, listing_id, now=NOW, tools=tools)
    assert len(people) == 3


def test_no_domain_means_no_site_and_no_guess(conn):
    add_listings(conn, [RawListing(**{**_fields(LISTING), "company_domain": None})], now=NOW)
    listing_id = list_live(conn, now=NOW)[0].id
    search = FakeSearch()
    tools, crawled = _tools(conn, search=search)
    people = research_listing(conn, listing_id, now=NOW, tools=tools)
    assert crawled == []
    assert people
    assert all(p.email is None and p.no_guess_reason == NO_DOMAIN for p in people)
    assert not any("email address formats" in p for p in search.prompts)


def test_a_listing_that_is_gone_is_a_lookup_error(conn, listing_id):
    tools, _ = _tools(conn)
    with pytest.raises(LookupError):
        research_listing(conn, listing_id, now=NOW + timedelta(days=15), tools=tools)


def test_research_again_keeps_a_confirmed_guess(conn, listing_id):
    from medici.listings.store import set_guess_status

    tools, _ = _tools(conn)
    first = research_listing(conn, listing_id, now=NOW, tools=tools)
    kept = first[0]
    set_guess_status(conn, kept.id, "confirmed")
    tools, _ = _tools(conn)
    again = research_listing(conn, listing_id, now=NOW, tools=tools)
    assert any(p.name == kept.name and p.guess_status == "confirmed" for p in again)
    assert len(again) == 3


def test_the_posting_is_built_from_the_listing_without_a_model():
    posting = posting_for(LISTING)
    assert (posting.company, posting.domain, posting.title) == (
        COMPANY,
        DOMAIN,
        "Software Development Co-op",
    )
    assert "C++ and Python" in posting.team_text
    assert posting.named_contact is None


def _fields(raw: RawListing) -> dict:
    return {name: getattr(raw, name) for name in RawListing.__slots__}


def test_someone_only_the_model_doubts_is_saved_with_low_confidence(conn, listing_id):
    class Unsure(FakeSearch):
        def search(self, prompt, *, max_searches):
            reply = super().search(prompt, max_searches=max_searches)
            return replace(reply, text=reply.text.replace("CURRENT", "UNSURE"))

    tools, _ = _tools(conn, search=Unsure())
    people = research_listing(conn, listing_id, now=NOW, tools=tools)
    assert len(people) == 3
    assert {person.confidence for person in people} == {"low"}


# --- without web search (E17-4) ----------------------------------------------------------------


@pytest.mark.parametrize("domain", [None, "", "localhost", "127.0.0.1", "linkedin.com"])
def test_with_no_search_and_no_site_there_is_a_reason_and_nothing_changes(conn, domain):
    add_listings(conn, [RawListing(**{**_fields(LISTING), "company_domain": domain})], now=NOW)
    listing_id = list_live(conn, now=NOW)[0].id
    tools, crawled = _tools(conn)
    before = research_listing(conn, listing_id, now=NOW, tools=tools)
    crawled.clear()
    with pytest.raises(NoWebSearchError, match="No web search is chosen. Add an Anthropic or Open"):
        research_listing(conn, listing_id, now=NOW, tools=replace(tools, search=None))
    assert crawled == []
    assert before and list_people(conn, listing_id, now=NOW) == before


def test_with_no_search_the_companys_own_site_is_read(conn, listing_id):
    quote = f"Tamsin Rook, Talent Acquisition Specialist at {COMPANY}"
    page = Page(markdown=quote, url=f"https://{DOMAIN}/team", fetched_at=0.0)
    row = {"name": "Tamsin Rook", "role_text": "Talent Acquisition Specialist", "excerpt": quote}
    tools, _ = _tools(conn, pages=[page], site_people=[row])
    people = research_listing(conn, listing_id, now=NOW, tools=replace(tools, search=None))
    assert [(p.name, p.company_confirmed) for p in people] == [("Tamsin Rook", True)]


def test_a_failed_search_keeps_its_message_and_saves_nobody(conn, listing_id):
    class Broken:
        def search(self, prompt, *, max_searches):  # noqa: ARG002
            raise ModelError("web search failed: unavailable")

    tools, _ = _tools(conn, search=Broken())
    with pytest.raises(WebSearchError, match="web search failed: unavailable"):
        research_listing(conn, listing_id, now=NOW, tools=tools)
    assert list_people(conn, listing_id, now=NOW) == []
