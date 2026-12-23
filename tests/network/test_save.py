"""E6-1: saved contacts. Nothing saves without a click; delete and export work.

All people, companies and addresses are invented.
"""

from __future__ import annotations

import ast
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from medici.listings.models import ListingPerson
from medici.network.save import (
    SaveClick,
    delete_all_saved,
    delete_saved,
    export_saved,
    list_saved,
    save_on_click,
)
from medici.optout.service import opt_out
from medici.store.contacts import SuppressedContactError, save_contact
from medici.store.db import connect, init_schema

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
KEY = b"test-only-suppression-key-32-bytes-min!!"
COMPANY = "Brightloom Robotics"
SRC = Path(__file__).resolve().parents[2] / "src" / "medici"


def _person(name: str, email: str | None = None) -> ListingPerson:
    return ListingPerson(
        id=7,
        name=name,
        role_text="Technical Recruiter",
        label="recruiter",
        confidence="high",
        source_url="https://brightloom.example.test/team/",
        excerpt=f"{name} Technical Recruiter",
        company_confirmed=True,
        email=email,
        email_alternate=None,
        email_sources=(),
        no_guess_reason=None if email else "No published addresses.",
    )


MARISOL = _person("Marisol Quenby", "marisol.quenby@brightloom.example.test")
TOBIAS = _person("Tobias Wrenfield")


def _click(person=MARISOL, owner="user-a", company=COMPANY):
    return SaveClick(owner_id=owner, company=company, person=person, clicked_at=NOW)


@pytest.fixture
def conn():
    connection = connect(":memory:")
    init_schema(connection)
    yield connection
    connection.close()


def test_a_click_saves_the_person_for_that_user_only(conn):
    saved = save_on_click(conn, _click(), key=KEY)
    assert saved.name == "Marisol Quenby"
    assert saved.saved is True
    assert saved.expires_at == NOW + timedelta(days=180)
    assert [c.name for c in list_saved(conn, owner_id="user-a", now=NOW)] == ["Marisol Quenby"]
    assert list_saved(conn, owner_id="user-b", now=NOW) == []


def test_a_save_needs_a_click_object_not_a_flag(conn):
    for not_a_click in (None, True, {"owner_id": "user-a"}, MARISOL):
        with pytest.raises(TypeError):
            save_on_click(conn, not_a_click, key=KEY)
    assert list_saved(conn, owner_id="user-a", now=NOW) == []


def test_a_click_needs_an_owner_a_company_and_a_person():
    with pytest.raises(ValueError):
        SaveClick(owner_id=" ", company=COMPANY, person=MARISOL, clicked_at=NOW)
    with pytest.raises(ValueError):
        SaveClick(owner_id="user-a", company="", person=MARISOL, clicked_at=NOW)
    with pytest.raises(ValueError):
        SaveClick(
            owner_id="user-a", company=COMPANY, person=MARISOL, clicked_at=NOW.replace(tzinfo=None)
        )


def test_contacts_kept_without_a_click_are_not_in_the_saved_list(conn):
    save_contact(
        conn,
        owner_id="user-a",
        name="Dov Harkness",
        company=COMPANY,
        role_text="Manager",
        source_url="https://brightloom.example.test/team/",
        excerpt="Dov Harkness Manager",
        saved=False,
        now=NOW,
        identifier="Dov Harkness",
        suppression_key=KEY,
    )
    assert list_saved(conn, owner_id="user-a", now=NOW) == []
    assert export_saved(conn, owner_id="user-a", now=NOW)["contacts"] == []


def test_saving_the_same_person_twice_keeps_one_entry(conn):
    first = save_on_click(conn, _click(), key=KEY)
    again = save_on_click(conn, _click(), key=KEY)
    assert again.id == first.id
    assert len(list_saved(conn, owner_id="user-a", now=NOW)) == 1


def test_an_opted_out_person_cannot_be_saved(conn):
    opt_out(conn, "marisol.quenby@brightloom.example.test", key=KEY)
    with pytest.raises(SuppressedContactError):
        save_on_click(conn, _click(), key=KEY)
    assert list_saved(conn, owner_id="user-a", now=NOW) == []


def test_delete_removes_one_entry_and_only_for_its_owner(conn):
    marisol = save_on_click(conn, _click(), key=KEY)
    save_on_click(conn, _click(TOBIAS), key=KEY)
    theirs = save_on_click(conn, _click(owner="user-b"), key=KEY)

    assert delete_saved(conn, owner_id="user-b", contact_id=marisol.id) is False  # not B's
    assert delete_saved(conn, owner_id="user-a", contact_id=marisol.id) is True
    assert delete_saved(conn, owner_id="user-a", contact_id=marisol.id) is False  # already gone
    assert [c.name for c in list_saved(conn, owner_id="user-a", now=NOW)] == ["Tobias Wrenfield"]
    assert [c.id for c in list_saved(conn, owner_id="user-b", now=NOW)] == [theirs.id]


def test_delete_all_clears_one_users_list(conn):
    save_on_click(conn, _click(), key=KEY)
    save_on_click(conn, _click(TOBIAS), key=KEY)
    save_on_click(conn, _click(owner="user-b"), key=KEY)
    assert delete_all_saved(conn, owner_id="user-a") == 2
    assert list_saved(conn, owner_id="user-a", now=NOW) == []
    assert len(list_saved(conn, owner_id="user-b", now=NOW)) == 1


def test_export_gives_the_users_saved_contacts_and_nothing_secret(conn):
    save_on_click(conn, _click(), key=KEY)
    save_on_click(conn, _click(TOBIAS), key=KEY)
    save_on_click(conn, _click(_person("Saskia Penhallow"), owner="user-b"), key=KEY)

    exported = export_saved(conn, owner_id="user-a", now=NOW)
    text = json.dumps(exported)  # plain JSON, ready to download
    assert exported["exported_at"] == NOW.isoformat()
    assert [c["name"] for c in exported["contacts"]] == ["Marisol Quenby", "Tobias Wrenfield"]
    first = exported["contacts"][0]
    assert set(first) == {
        "name",
        "company",
        "role_text",
        "source_url",
        "excerpt",
        "saved_at",
        "last_verified_at",
        "expires_at",
    }
    assert "Saskia" not in text  # another user's
    assert "owner" not in text and "hmac" not in text.lower()


def test_expired_entries_are_neither_listed_nor_exported(conn):
    save_on_click(conn, _click(), key=KEY)
    later = NOW + timedelta(days=181)
    assert list_saved(conn, owner_id="user-a", now=later) == []
    assert export_saved(conn, owner_id="user-a", now=later)["contacts"] == []


def _calls(tree: ast.AST, name: str) -> list[ast.Call]:
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", getattr(node.func, "attr", None)) == name
    ]


def test_only_the_click_path_saves_a_contact_as_saved():
    """Nothing else in Medici may store a contact with saved=True, or call save_on_click
    outside a request handler: research, refresh and drafting never save."""
    offenders = []
    for path in SRC.rglob("*.py"):
        rel = path.relative_to(SRC).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for call in _calls(tree, "save_contact"):
            saved = next((k.value for k in call.keywords if k.arg == "saved"), None)
            literal_false = isinstance(saved, ast.Constant) and saved.value is False
            if rel != "network/save.py" and not literal_false:
                offenders.append(f"{rel}:{call.lineno} save_contact")
        for call in _calls(tree, "save_on_click"):
            if rel != "network/save.py" and not rel.startswith("api/"):
                offenders.append(f"{rel}:{call.lineno} save_on_click")
    assert offenders == []
