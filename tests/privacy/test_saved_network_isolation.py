"""E6-3: one user's saved network is private to them, and an opt-out clears every list.

Covers the saved-network API (``medici.network.save`` and ``medici.network.verify``): user B
never sees, changes or re-checks user A's saved contacts, and a suppression hit removes the
person from both users' saved lists and from the listing they were found on. The store-level
cascade is in ``tests/optout/test_saved_contact_cascade.py``. All people are invented.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError

import pytest

from medici.fetch.fetcher import Page
from medici.listings.models import ListingPerson, RawListing
from medici.listings.store import add_listings, init_listings, list_live, list_people, save_people
from medici.network.save import (
    SaveClick,
    delete_all_saved,
    delete_saved,
    export_saved,
    list_saved,
    save_on_click,
)
from medici.network.verify import (
    CHECKS_TABLE,
    is_stale,
    list_stale,
    reverify_saved,
    stale_since,
)
from medici.optout.service import PersonKey, opt_out, opt_out_person
from medici.store.contacts import SuppressedContactError, get_contact
from medici.store.db import connect, init_schema

pytestmark = pytest.mark.privacy

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
KEY = b"test-only-suppression-key-32-bytes-min!!"
COMPANY = "Brightloom Robotics"
TEAM_PAGE = "https://brightloom.example.test/team/"
MARISOL_EMAIL = "marisol.quenby@brightloom.example.test"
A, B = "user-a", "user-b"


def _person(name: str, label: str, excerpt: str, email: str | None = None) -> ListingPerson:
    return ListingPerson(
        id=None,
        name=name,
        role_text="Technical Recruiter" if label == "recruiter" else "Software Engineer",
        label=label,
        confidence="high",
        source_url=TEAM_PAGE,
        excerpt=excerpt,
        company_confirmed=True,
        email=email,
        email_alternate=None,
        email_sources=(),
        no_guess_reason=None if email else "No published addresses.",
    )


MARISOL = _person(
    "Marisol Quenby", "recruiter", "Marisol Quenby Technical Recruiter", MARISOL_EMAIL
)
TOBIAS = _person("Tobias Wrenfield", "team", "Tobias Wrenfield Senior Software Engineer")
PAGE = Page(
    markdown="## Marisol Quenby\n\nTechnical Recruiter\n\n"
    "## Tobias Wrenfield\n\nSenior Software Engineer",
    url=TEAM_PAGE,
    fetched_at=0.0,
)


class _Fetcher:
    """Serves the team page and records every URL asked for."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def get(self, url: str) -> Page:
        self.calls.append(url)
        return PAGE


class _GoneFetcher:
    """Every page answers 404."""

    def get(self, url: str) -> Page:
        raise HTTPError(url, 404, "Not Found", {}, None)


@pytest.fixture
def conn():
    connection = connect(":memory:")
    init_schema(connection)
    init_listings(connection)
    yield connection
    connection.close()


@pytest.fixture
def listing(conn):
    """A live listing whose research found Marisol and Tobias, as the review screen shows them."""
    add_listings(
        conn,
        [
            RawListing(
                source="simplify",
                company=COMPANY,
                title="Robotics intern",
                url="https://jobs.example.test/1",
                locations=("Toronto, ON",),
                posted_at=NOW - timedelta(days=1),
            )
        ],
        now=NOW,
    )
    (live,) = list_live(conn, now=NOW)
    save_people(conn, live.id, [MARISOL, TOBIAS], now=NOW)
    return live.id


def _shown(conn, listing_id: int, name: str) -> ListingPerson:
    return next(p for p in list_people(conn, listing_id, now=NOW) if p.name == name)


def _save(conn, person: ListingPerson, owner: str, *, at: datetime = NOW):
    click = SaveClick(owner_id=owner, company=COMPANY, person=person, clicked_at=at)
    return save_on_click(conn, click, key=KEY)


def _names(conn, owner: str) -> set[str]:
    return {c.name for c in list_saved(conn, owner_id=owner, now=NOW)}


# --- User B never sees user A's saved contact ---------------------------------------------------


def test_user_b_never_sees_user_a_saved_contact_in_any_read(conn):
    mine = _save(conn, MARISOL, A)

    assert list_saved(conn, owner_id=B, now=NOW) == []
    assert get_contact(conn, mine.id, owner_id=B) is None
    exported = export_saved(conn, owner_id=B, now=NOW)
    assert exported["contacts"] == []
    dumped = json.dumps(exported)
    assert "Marisol" not in dumped and "brightloom" not in dumped
    assert _names(conn, A) == {"Marisol Quenby"}


@pytest.mark.parametrize(
    "near_miss", ["USER-A", "user-a ", " user-a", "user-%", "user-_", "%", "*"]
)
def test_an_owner_id_that_only_looks_like_user_a_sees_nothing(conn, near_miss):
    _save(conn, MARISOL, A)

    assert list_saved(conn, owner_id=near_miss, now=NOW) == []
    assert export_saved(conn, owner_id=near_miss, now=NOW)["contacts"] == []
    assert delete_all_saved(conn, owner_id=near_miss) == 0
    assert _names(conn, A) == {"Marisol Quenby"}


def test_each_user_saving_the_same_person_gets_a_separate_entry(conn):
    mine = _save(conn, MARISOL, A)
    theirs = _save(conn, MARISOL, B, at=NOW + timedelta(hours=1))

    assert mine.id != theirs.id
    assert delete_saved(conn, owner_id=B, contact_id=mine.id) is False
    assert delete_saved(conn, owner_id=A, contact_id=mine.id) is True
    assert list_saved(conn, owner_id=A, now=NOW) == []
    (left,) = export_saved(conn, owner_id=B, now=NOW)["contacts"]
    assert left["saved_at"] == (NOW + timedelta(hours=1)).isoformat()


def test_user_b_rechecks_never_fetch_renew_or_delete_user_a_entries(conn):
    old = _save(conn, MARISOL, A)
    fetcher = _Fetcher()

    later = NOW + timedelta(days=200)
    report = reverify_saved(conn, fetcher, owner_id=B, now=later)

    assert fetcher.calls == []
    assert report.verified == report.gone == report.unreachable == ()
    assert report.deleted == 0
    kept = get_contact(conn, old.id, owner_id=A)
    assert kept is not None and kept.last_verified_at == NOW, "B's run must not touch A's entry"


def test_a_recheck_renews_only_the_users_own_copy(conn):
    mine = _save(conn, MARISOL, A)
    theirs = _save(conn, MARISOL, B)
    later = NOW + timedelta(days=30)

    report = reverify_saved(conn, _Fetcher(), owner_id=B, now=later)

    assert report.verified == (theirs.id,)
    assert get_contact(conn, theirs.id, owner_id=B).last_verified_at == later
    assert get_contact(conn, mine.id, owner_id=A).last_verified_at == NOW


def test_a_stale_mark_belongs_to_one_user_only(conn):
    mine = _save(conn, MARISOL, A)
    theirs = _save(conn, MARISOL, B)

    reverify_saved(conn, _GoneFetcher(), owner_id=B, now=NOW + timedelta(days=1))

    assert [c.id for c in list_stale(conn, owner_id=B, now=NOW)] == [theirs.id]
    assert list_stale(conn, owner_id=A, now=NOW) == []
    assert not is_stale(conn, owner_id=A, contact_id=mine.id)
    assert not is_stale(conn, owner_id=A, contact_id=theirs.id), "A must not read B's mark"


def test_user_b_never_reads_user_a_stale_mark(conn):
    mine = _save(conn, MARISOL, A)

    reverify_saved(conn, _GoneFetcher(), owner_id=A, now=NOW + timedelta(days=1))

    assert stale_since(conn, owner_id=A, contact_id=mine.id) == NOW + timedelta(days=1)
    assert stale_since(conn, owner_id=B, contact_id=mine.id) is None
    assert not is_stale(conn, owner_id=B, contact_id=mine.id)
    assert list_stale(conn, owner_id=B, now=NOW) == []


# --- A suppression hit clears both lists --------------------------------------------------------


def test_an_opt_out_by_email_clears_both_users_saved_lists(conn, listing):
    _save(conn, _shown(conn, listing, "Marisol Quenby"), A)
    # B saved her before an address was guessed: the entry has only her name and company.
    _save(conn, replace(MARISOL, email=None, no_guess_reason="No published addresses."), B)
    _save(conn, TOBIAS, A)
    _save(conn, TOBIAS, B)

    opt_out(conn, MARISOL_EMAIL, key=KEY)

    assert _names(conn, A) == {"Tobias Wrenfield"}
    assert _names(conn, B) == {"Tobias Wrenfield"}
    for owner in (A, B):
        assert "Marisol" not in json.dumps(export_saved(conn, owner_id=owner, now=NOW))


def test_an_opt_out_clears_both_saved_lists_and_the_listing(conn, listing):
    for owner in (A, B):
        _save(conn, _shown(conn, listing, "Marisol Quenby"), owner)
        _save(conn, _shown(conn, listing, "Tobias Wrenfield"), owner)

    opt_out_person(conn, PersonKey("Marisol Quenby", COMPANY, MARISOL_EMAIL), key=KEY)

    assert _names(conn, A) == _names(conn, B) == {"Tobias Wrenfield"}
    assert [p.name for p in list_people(conn, listing, now=NOW)] == ["Tobias Wrenfield"]


def test_an_opt_out_by_name_and_company_clears_both_saved_lists(conn, listing):
    for owner in (A, B):
        _save(conn, _shown(conn, listing, "Marisol Quenby"), owner)
        _save(conn, _shown(conn, listing, "Tobias Wrenfield"), owner)

    opt_out_person(conn, PersonKey("Tobias Wrenfield", COMPANY), key=KEY)

    assert _names(conn, A) == _names(conn, B) == {"Marisol Quenby"}
    assert [p.name for p in list_people(conn, listing, now=NOW)] == ["Marisol Quenby"]


def test_after_a_suppression_hit_neither_user_can_save_the_person_again(conn):
    _save(conn, MARISOL, A)
    opt_out(conn, MARISOL_EMAIL, key=KEY)

    for owner in (A, B):
        with pytest.raises(SuppressedContactError):
            _save(conn, MARISOL, owner, at=NOW + timedelta(days=1))
        assert list_saved(conn, owner_id=owner, now=NOW + timedelta(days=1)) == []


def test_a_recheck_cannot_bring_back_an_opted_out_person(conn):
    _save(conn, MARISOL, A)
    _save(conn, MARISOL, B)
    opt_out(conn, MARISOL_EMAIL, key=KEY)
    later = NOW + timedelta(days=7)

    for owner in (A, B):
        fetcher = _Fetcher()
        report = reverify_saved(conn, fetcher, owner_id=owner, now=later)
        assert report.verified == ()
        assert fetcher.calls == [], "nothing is left to re-check"
        assert list_saved(conn, owner_id=owner, now=later) == []


def test_an_opt_out_during_a_recheck_is_not_undone_by_it(conn):
    mine = _save(conn, MARISOL, A)
    theirs = _save(conn, MARISOL, B)

    class _OptOutMidway(_Fetcher):
        def get(self, url: str) -> Page:
            opt_out(conn, MARISOL_EMAIL, key=KEY)
            return super().get(url)

    later = NOW + timedelta(days=7)
    reverify_saved(conn, _OptOutMidway(), owner_id=A, now=later)

    assert get_contact(conn, mine.id, owner_id=A) is None
    assert get_contact(conn, theirs.id, owner_id=B) is None
    assert list_saved(conn, owner_id=A, now=later) == list_saved(conn, owner_id=B, now=later) == []
    assert conn.execute(f"SELECT COUNT(*) FROM {CHECKS_TABLE}").fetchone()[0] == 0


def test_an_opt_out_clears_both_users_stale_lists(conn):
    for owner in (A, B):
        _save(conn, MARISOL, owner)
        reverify_saved(conn, _GoneFetcher(), owner_id=owner, now=NOW + timedelta(days=1))
        assert len(list_stale(conn, owner_id=owner, now=NOW)) == 1

    opt_out(conn, MARISOL_EMAIL, key=KEY)

    assert list_stale(conn, owner_id=A, now=NOW) == list_stale(conn, owner_id=B, now=NOW) == []
    assert conn.execute(f"SELECT COUNT(*) FROM {CHECKS_TABLE}").fetchone()[0] == 0


def test_an_opt_out_spares_a_namesake_at_another_company(conn):
    _save(conn, MARISOL, A)
    namesake = SaveClick(
        owner_id=B,
        company="Elsewhere Instruments",
        person=_person("Marisol Quenby", "recruiter", "Marisol Quenby Technical Recruiter"),
        clicked_at=NOW,
    )
    save_on_click(conn, namesake, key=KEY)

    opt_out(conn, MARISOL_EMAIL, key=KEY)

    assert list_saved(conn, owner_id=A, now=NOW) == []
    assert [c.company for c in list_saved(conn, owner_id=B, now=NOW)] == ["Elsewhere Instruments"]
