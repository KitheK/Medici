"""E9-2: the pipeline stages, as tools an agent can call. Only the research tools save."""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal

import pytest

from medici.agent.loop import MAX_RESULT_CHARS
from medici.agent.pause import SaveRequest
from medici.agent.tools import MAX_LISTED, SAVING_TOOLS, ToolError, build_tools
from medici.batch.budget import Budget, BudgetExhausted
from medici.batch.runner import FetcherPool
from medici.fetch import Page
from medici.listings.store import list_people
from medici.model.fake import FakeModelClient
from medici.store.identity import PersonKey
from tests.batch.batch_fixture import COMPANY, HOSTS, NOW, PEOPLE, Rig, database

PLENTY = Decimal("100")


@pytest.fixture
def store():
    conn, ids = database(3)
    yield conn, ids
    conn.close()


def _tools(conn, rig, *, approve=None, budget=None, suppressed=(), client=None):
    def make_tools(conn_, posting):
        tools = rig.make_tools(conn_, posting)
        return replace(tools, is_suppressed=lambda person: person.name in suppressed)

    return build_tools(
        conn,
        now=NOW,
        budget=budget or Budget(PLENTY),
        approve=approve or (lambda _request: False),
        make_tools=make_tools,
        pool=FetcherPool(rig.make_fetcher),
        client=client or rig.model,
    )


def test_the_stages_are_tools_and_there_is_no_send_tool(store):
    conn, _ids = store
    tools = _tools(conn, Rig())
    assert set(tools) == {
        "list_listings",
        "read_listing",
        "parse_posting",
        "fetch_site",
        "extract_contacts",
        "score_contacts",
        "research_listing",
        "research_listings",
    }
    assert {name for name, tool in tools.items() if tool.saves} == SAVING_TOOLS
    for name, tool in tools.items():
        assert not any(word in name for word in ("send", "email", "mail", "connect", "message"))
        assert tool.description and tool.input_schema["type"] == "object"


def test_list_listings_gives_the_newest_by_id_title_and_company(store):
    conn, ids = store
    rig = Rig()
    tools = _tools(conn, rig, approve=lambda _r: True)
    tools["research_listing"].run({"listing_id": ids[1]})
    calls = rig.model.calls
    result = tools["list_listings"].run({})
    assert result["live"] == 3
    assert [row["listing_id"] for row in result["newest"]] == ids
    assert result["newest"][0]["title"] == "Software Engineering Intern 0"
    assert result["newest"][0]["company"] == COMPANY
    assert [row["people_saved"] > 0 for row in result["newest"]] == [False, True, False]
    assert not any(name in str(result) for name in PEOPLE)
    assert rig.model.calls == calls


def test_list_listings_fits_in_what_the_planner_is_shown():
    conn, _ids = database(60)
    conn.execute("UPDATE listings SET title = ?, company = ?", ("T" * 500, "C" * 500))
    result = _tools(conn, Rig())["list_listings"].run({})
    assert result["live"] == 60 and len(result["newest"]) == MAX_LISTED
    assert len(json.dumps(result)) <= MAX_RESULT_CHARS
    conn.close()


def test_read_listing_gives_the_posting_without_a_model_call(store):
    conn, ids = store
    rig = Rig()
    result = _tools(conn, rig)["read_listing"].run({"listing_id": ids[0]})
    assert result["company"] == COMPANY
    assert result["domain"] in HOSTS
    assert rig.model.calls == 0


def test_a_missing_listing_is_a_tool_error(store):
    conn, _ids = store
    with pytest.raises(ToolError):
        _tools(conn, Rig())["read_listing"].run({"listing_id": 999})


def test_parse_posting_uses_the_model_within_the_budget(store):
    conn, _ids = store
    rig = Rig()
    budget = Budget(PLENTY)
    reply = {
        "company": "Brightloom Robotics",
        "domain": "brightloom.example.test",
        "title": "Intern",
        "team_text": "Fleet Software",
        "named_contact": "",
    }
    tools = _tools(conn, rig, budget=budget, client=FakeModelClient([reply]))
    result = tools["parse_posting"].run(
        {
            "text": "Brightloom Robotics (brightloom.example.test) is hiring an Intern for "
            "Fleet Software."
        }
    )
    assert result["company"] == "Brightloom Robotics"
    assert result["named_contact"] is False
    assert budget.spent.model_calls == 1


def test_fetch_extract_and_score_find_people_without_saving_them(store):
    conn, ids = store
    rig = Rig()
    tools = _tools(conn, rig)

    pages = tools["fetch_site"].run({"listing_id": ids[0]})["pages"]
    assert pages and all(page["url"].startswith("https://") for page in pages)
    assert all(set(page) == {"url", "characters"} for page in pages)  # no page text

    found = tools["extract_contacts"].run({"listing_id": ids[0]})
    assert found["contacts"] > 3 and found["pages"] == len(pages)
    assert set(found) == {"contacts", "pages"}  # counts only: no names reach the planner

    chosen = tools["score_contacts"].run({"listing_id": ids[0]})["people"]
    assert 0 < len(chosen) <= 3
    assert [p["label"] for p in chosen].count("suspected recruiter") <= 1
    assert {p["label"] for p in chosen} <= {"suspected recruiter", "suspected team member"}
    assert all(p["source_url"] and p["excerpt"] for p in chosen)

    assert list_people(conn, ids[0], now=NOW) == []  # nothing was saved


def test_the_stage_tools_share_the_per_host_limit(store):
    conn, ids = store
    rig = Rig()
    tools = _tools(conn, rig)
    for listing_id in ids:
        tools["fetch_site"].run({"listing_id": listing_id})
    for times in rig.transport.times().values():
        gaps = [b - a for a, b in zip(times, times[1:], strict=False)]
        assert min(gaps) >= 1.0 - 1e-9


def test_extract_and_score_need_the_site_fetched_first(store):
    conn, ids = store
    tools = _tools(conn, Rig())
    with pytest.raises(ToolError):
        tools["extract_contacts"].run({"listing_id": ids[0]})
    with pytest.raises(ToolError):
        tools["score_contacts"].run({"listing_id": ids[0]})


def test_score_leaves_out_people_who_opted_out(store):
    conn, ids = store
    rig = Rig()
    first = _tools(conn, rig)
    first["fetch_site"].run({"listing_id": ids[0]})
    first["extract_contacts"].run({"listing_id": ids[0]})
    everyone = {p["name"] for p in first["score_contacts"].run({"listing_id": ids[0]})["people"]}
    gone = sorted(everyone)[0]

    tools = _tools(conn, rig, suppressed={gone})
    tools["fetch_site"].run({"listing_id": ids[0]})
    tools["extract_contacts"].run({"listing_id": ids[0]})
    names = {p["name"] for p in tools["score_contacts"].run({"listing_id": ids[0]})["people"]}
    assert gone not in names


def test_research_does_nothing_until_a_person_says_yes(store):
    conn, ids = store
    rig = Rig()
    result = _tools(conn, rig)["research_listing"].run({"listing_id": ids[0]})
    assert result == {"status": "declined", "saved": False}
    assert list_people(conn, ids[0], now=NOW) == []
    assert rig.model.calls == 0 and rig.transport.requests == []


def test_research_saves_after_a_yes_and_says_what_it_asked(store):
    conn, ids = store
    rig = Rig()
    asked: list[SaveRequest] = []

    def approve(request: SaveRequest) -> bool:
        asked.append(request)
        return True

    result = _tools(conn, rig, approve=approve)["research_listing"].run({"listing_id": ids[0]})
    assert result["status"] == "done" and result["people"] > 0
    assert len(list_people(conn, ids[0], now=NOW)) == result["people"]
    assert len(asked) == 1
    assert str(ids[0]) in asked[0].what and "save" in asked[0].what.lower()


def test_research_many_asks_once_for_the_whole_list(store):
    conn, ids = store
    rig = Rig()
    asked: list[SaveRequest] = []
    tools = _tools(conn, rig, approve=lambda r: asked.append(r) or True)
    result = tools["research_listings"].run({"listing_ids": ids})
    assert result["done"] == 3 and result["stopped_because"] is None
    assert len(asked) == 1
    assert all(str(listing_id) in asked[0].what for listing_id in ids)
    assert all(list_people(conn, listing_id, now=NOW) for listing_id in ids)


def test_the_budget_covers_the_stage_tools_too(store):
    conn, ids = store
    rig = Rig()
    tools = _tools(conn, rig, budget=Budget("0.000001"))
    tools["fetch_site"].run({"listing_id": ids[0]})
    with pytest.raises(BudgetExhausted):
        tools["extract_contacts"].run({"listing_id": ids[0]})
    assert rig.model.calls == 0


def test_opt_out_checks_that_fail_are_not_swallowed(store):
    conn, ids = store
    rig = Rig()

    def make_tools(conn_, posting):
        def broken(_person: PersonKey) -> bool:
            raise RuntimeError("no suppression key")

        return replace(rig.make_tools(conn_, posting), is_suppressed=broken)

    tools = build_tools(
        conn,
        now=NOW,
        budget=Budget(PLENTY),
        approve=lambda _r: False,
        make_tools=make_tools,
        pool=FetcherPool(rig.make_fetcher),
    )
    tools["fetch_site"].run({"listing_id": ids[0]})
    with pytest.raises(RuntimeError):  # the first check is when people are extracted
        tools["extract_contacts"].run({"listing_id": ids[0]})


def test_too_many_listings_are_refused_before_anyone_is_asked(store):
    conn, _ids = store
    asked: list[SaveRequest] = []
    tools = _tools(conn, Rig(), approve=lambda r: asked.append(r) or True)
    with pytest.raises(ToolError):
        tools["research_listings"].run({"listing_ids": list(range(1, 102))})
    assert asked == []


def test_the_approval_names_the_listing_by_title_and_company(store):
    conn, ids = store
    asked: list[SaveRequest] = []
    tools = _tools(conn, Rig(), approve=lambda r: asked.append(r) or False)
    tools["research_listing"].run({"listing_id": ids[0]})
    tools["research_listings"].run({"listing_ids": [ids[0], 999]})
    assert f"{ids[0]}: Software Engineering Intern 0 at {COMPANY}" in asked[0].what
    assert "Budget left: $100." in asked[0].what
    assert "suspected" in asked[0].what and "not confirmed" in asked[0].what
    assert "999: no live listing" in asked[1].what


def test_a_spent_budget_is_refused_before_anyone_is_asked(store):
    conn, ids = store
    asked: list[SaveRequest] = []
    budget = Budget("0")
    tools = _tools(conn, Rig(), approve=lambda r: asked.append(r) or True, budget=budget)
    with pytest.raises(ToolError):
        tools["research_listing"].run({"listing_id": ids[0]})
    assert asked == []


def test_extract_leaves_out_people_who_opted_out(store):
    conn, ids = store
    rig = Rig()
    everyone = _tools(conn, rig)
    everyone["fetch_site"].run({"listing_id": ids[0]})
    every = everyone["extract_contacts"].run({"listing_id": ids[0]})["contacts"]

    tools = _tools(conn, rig, suppressed=set(PEOPLE[:3]))
    tools["fetch_site"].run({"listing_id": ids[0]})
    assert tools["extract_contacts"].run({"listing_id": ids[0]})["contacts"] < every
    chosen = tools["score_contacts"].run({"listing_id": ids[0]})["people"]
    assert not {p["name"] for p in chosen} & set(PEOPLE[:3])


def test_research_on_a_listing_that_is_gone_is_refused_before_anyone_is_asked(store):
    conn, _ids = store
    asked: list[SaveRequest] = []
    tools = _tools(conn, Rig(), approve=lambda r: asked.append(r) or True)
    with pytest.raises(ToolError):
        tools["research_listing"].run({"listing_id": 999})
    assert asked == []


def test_with_no_approver_nothing_is_saved(store):
    conn, ids = store
    rig = Rig()
    tools = build_tools(
        conn,
        now=NOW,
        budget=Budget(PLENTY),
        make_tools=rig.make_tools,
        pool=FetcherPool(rig.make_fetcher),
        client=rig.model,
    )
    assert tools["research_listing"].run({"listing_id": ids[0]})["status"] == "declined"
    assert list_people(conn, ids[0], now=NOW) == []


def test_a_named_contact_is_never_passed_to_the_planner(store):
    conn, _ids = store
    text = "Brightloom Robotics is hiring. Contact Marisol Quenby with questions."
    reply = {
        "company": "Brightloom Robotics",
        "domain": "",
        "title": "Intern",
        "team_text": "",
        "named_contact": "Marisol Quenby",
    }
    tools = _tools(conn, Rig(), client=FakeModelClient([reply]))
    result = tools["parse_posting"].run({"text": text})
    assert result["named_contact"] is True
    assert "Marisol" not in str(result)


def test_a_long_title_is_cut_in_the_approval(store):
    conn, ids = store
    conn.execute("UPDATE listings SET title = ? WHERE id = ?", ("T" * 500, ids[0]))
    asked: list[SaveRequest] = []
    _tools(conn, Rig(), approve=lambda r: asked.append(r) or False)["research_listing"].run(
        {"listing_id": ids[0]}
    )
    assert "T" * 81 not in asked[0].what and "T" * 79 + "…" in asked[0].what


# Someone who opted out by email alone


def _shown(conn, rig, listing_id, *, opted_out=()):
    """The names the planner is shown when exactly these addresses have opted out."""

    def make_tools(conn_, posting):
        tools = rig.make_tools(conn_, posting)
        return replace(tools, is_suppressed=lambda person: person.email in opted_out)

    tools = build_tools(
        conn,
        now=NOW,
        budget=Budget(PLENTY),
        make_tools=make_tools,
        pool=FetcherPool(rig.make_fetcher),
        client=rig.model,
    )
    tools["fetch_site"].run({"listing_id": listing_id})
    tools["extract_contacts"].run({"listing_id": listing_id})
    return [p["name"] for p in tools["score_contacts"].run({"listing_id": listing_id})["people"]]


@pytest.mark.privacy
@pytest.mark.parametrize("form", ["{first}.{last}", "{f}{last}", "{first}", "{last}_{first}"])
def test_someone_who_opted_out_by_email_alone_is_never_shown(store, form):
    conn, ids = store
    rig = Rig()
    gone = _shown(conn, rig, ids[0])[0]
    first, last = gone.lower().split()
    domain = _tools(conn, rig)["read_listing"].run({"listing_id": ids[0]})["domain"]
    address = f"{form.format(first=first, last=last, f=first[0])}@{domain}"
    assert gone not in _shown(conn, rig, ids[0], opted_out={address})


class OnePerson:
    """A company site whose one page is ``line``, and a model that reads ``name`` from it."""

    def __init__(self, name: str, line: str) -> None:
        self.name, self.line = name, line

    def complete_json(self, prompt, schema):  # noqa: ARG002
        row = {"name": self.name, "role_text": "Software Engineer", "excerpt": self.line}
        return {"contacts": [row]}

    def crawl(self, url, _fetcher):
        return [Page(url=url, markdown=self.line, fetched_at=0.0)]

    def rig(self) -> Rig:
        rig = Rig(model=self)
        plain = rig.make_tools
        rig.make_tools = lambda conn, posting: replace(plain(conn, posting), crawl=self.crawl)
        return rig


@pytest.mark.privacy
@pytest.mark.parametrize(
    ("name", "local"),
    [
        ("Jörg Müller", "joerg.mueller"),
        ("Jörg Müller", "jorg.muller"),
        ("Zoë Reed", "zoe.reed"),
        ("Mary Ann Lee", "mary.lee"),
        ("Ana de Souza", "adesouza"),
        ("Jean-Luc Moreau", "jeanluc.moreau"),
        ("Jean-Luc Moreau", "jean-luc.moreau"),
        ("Søren Holm", "soeren.holm"),
    ],
)
def test_names_of_every_shape_are_checked_by_email(store, name, local):
    conn, ids = store
    rig = OnePerson(name, f"{name}, Software Engineer, Fleet Software.").rig()
    domain = _tools(conn, rig)["read_listing"].run({"listing_id": ids[0]})["domain"]
    assert _shown(conn, rig, ids[0]) == [name]
    assert _shown(conn, rig, ids[0], opted_out={f"{local}@{domain}"}) == []


@pytest.mark.privacy
def test_an_excerpt_with_an_opted_out_address_is_never_shown(store):
    conn, ids = store
    address = "nickname@mail.example.test"  # not one any format would give
    name = PEOPLE[0]
    rig = OnePerson(name, f"{name}, Software Engineer, Fleet Software. {address}").rig()
    assert _shown(conn, rig, ids[0]) == [name]
    assert _shown(conn, rig, ids[0], opted_out={address}) == []
