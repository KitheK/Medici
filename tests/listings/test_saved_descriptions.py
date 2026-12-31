"""A description that names someone who opted out is blanked when it is saved (E3-7)."""

from __future__ import annotations

import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from medici.listings.models import RawListing
from medici.listings.optouts import OptOuts
from medici.listings.store import add_listings, blank_opted_out, init_listings, list_live
from medici.optout.service import opt_out_person
from medici.store.db import connect, init_schema
from medici.store.identity import PersonKey, opt_out_digests
from medici.store.suppression import SUPPRESSION_KEY_ENV, add_suppression, insert_digests

pytestmark = pytest.mark.privacy

NOW = datetime(2026, 12, 30, tzinfo=UTC)
KEY = "invented-opt-out-key-of-32-bytes-or-more"
WREN = PersonKey(name="Wren de la Tallow", company="Oakmoss Inc.")
ROW = RawListing("boards", "Oakmoss", "Intern", "https://jobs.example.test/1", (), NOW, None, None)
PLAIN = "You will write Python with a small team. Ask Robin Quillfeather."


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.setenv(SUPPRESSION_KEY_ENV, KEY)
    conn = connect(tmp_path / "medici.db")
    init_schema(conn)
    init_listings(conn)
    yield conn
    conn.close()


def save(conn, text: str | None, **changes) -> str | None:
    """What the database then holds: a description, "" for a blanked one, or None for none."""
    row = replace(ROW, description=text, **changes)
    add_listings(conn, [row], now=NOW)
    (held,) = conn.execute("SELECT description FROM listings WHERE url = ?", (row.url,)).fetchone()
    return held


@pytest.mark.parametrize("source", ["boards", "simplify", "pasted"])
def test_a_description_saved_after_the_opt_out_is_blanked(conn, source):
    opt_out_person(conn, WREN)
    assert save(conn, "Questions? Ask Wren de la Tallow, our recruiter.", source=source) == ""


@pytest.mark.parametrize(
    "text",
    [
        "WREN DE LA TALLOW",
        "wren de la tallow",
        "Contact:Wren\nde la\u00a0Tallow.",
        "Wr\u00e9n De-La Tallow's team",
        "(Wren de la Tallow)",
    ],
)
def test_the_name_is_recognised_however_it_is_written(conn, text):
    opt_out_person(conn, WREN)
    assert save(conn, f"Hello. {text} Bye.") == ""


@pytest.mark.parametrize(
    ("person", "text"),
    [
        (
            PersonKey(email="wren@oakmoss.example.test"),
            "To Wren@OAKMOSS.example.test.",
        ),
        (
            PersonKey(profile_url="https://www.profiles.example.test/wren/"),
            "See http://profiles.example.test/wren, or call.",
        ),
        (
            PersonKey(profile_url="https://profiles.example.test/wren"),
            "(profiles.example.test/wren)",
        ),
        (PersonKey(profile_url="https://wren.example.test"), "Her site is wren.example.test."),
        (
            PersonKey(profile_url="https://profiles.example.test/wren"),
            "See https://profiles.example.test/wren/?trk=job#top",
        ),
        (
            PersonKey(profile_url="https://profiles.example.test/?id=wren"),
            "See https://profiles.example.test/?id=wren.",
        ),
    ],
)
def test_an_address_of_the_person_counts_at_any_company(conn, person, text):
    opt_out_person(conn, person)
    assert save(conn, text, company="Fernhill") == ""


@pytest.mark.parametrize(
    "name",
    ["Ana-Maria del Carmen de la Tallow Wren", "A. B. C. D. E. F. G. H. I. O'Tallow Wren", "Wren"],
)
def test_long_and_short_names_count(conn, name):
    opt_out_person(conn, PersonKey(name=name, company="Oakmoss"))
    assert save(conn, f"Before {name.upper()} after.") == ""


@pytest.mark.parametrize("company", ["Oakmoss", '\u00c9cole "Oak" & Moss Ltd', "\u6728"])
def test_a_text_is_hashed_as_the_opt_out_store_hashes_a_person(conn, company):
    """If the two ever differed, nobody would be recognised any more."""
    name = "Zo\u00eb \u674e O'Tallow"
    opt_outs = OptOuts(
        frozenset(opt_out_digests(PersonKey(name, company), KEY.encode())), KEY.encode()
    )
    assert opt_outs.named_in(f"x {name} y", company)
    assert not opt_outs.named_in("x Zo\u00eb Tallow y", company)


def test_an_opt_out_of_the_first_release_still_counts(conn):
    add_suppression(conn, "Wren Tallow")
    assert save(conn, "Ask Wren Tallow today") == ""


@pytest.mark.parametrize(
    ("text", "company"),
    [
        (PLAIN, "Oakmoss"),
        ("Ask Wren de la Tallow.", "Fernhill"),  # a namesake at another company
        ("Ask Wren Tallow.", "Oakmoss"),
        ("Ask Wren de la Tallowby.", "Oakmoss"),
    ],
)
def test_others_stay(conn, text, company):
    opt_out_person(conn, WREN)
    assert save(conn, text, company=company) == text


def test_filling_a_gap_is_a_save_too(conn):
    opt_out_person(conn, WREN)
    assert save(conn, None) is None
    assert save(conn, "Ask Wren de la Tallow.") == ""
    assert save(conn, PLAIN) == ""  # it stays blank
    assert list_live(conn, now=NOW)[0].raw.description is None


def test_the_company_that_the_listing_has_counts_whatever_another_source_calls_it(conn):
    """Lists, boards and the user write one company in different ways."""
    opt_out_person(conn, WREN)
    text = "Ask Wren de la Tallow."
    save(conn, None)
    assert save(conn, text, company="Oakmoss Canada") == ""
    # In one refresh, the first row gives the listing its company.
    link = "https://jobs.example.test/7"
    first = replace(ROW, url=link)
    second = replace(ROW, url=link, company="Oakmoss Canada", description=text)
    add_listings(conn, [first, second], now=NOW)
    held = conn.execute("SELECT description FROM listings WHERE url = ?", (link,)).fetchone()
    assert held[0] == ""


def test_a_namesake_at_the_company_that_the_listing_has_stays(conn):
    opt_out_person(conn, WREN)
    save(conn, None, company="Fernhill")
    assert save(conn, "Ask Wren de la Tallow.") == "Ask Wren de la Tallow."


def test_descriptions_that_are_already_here_are_checked_too(conn):
    """Saved by an earlier version, after the opt-out."""
    save(conn, PLAIN)
    save(conn, PLAIN, url="https://jobs.example.test/2")
    opt_out_person(conn, WREN)
    conn.execute(
        "UPDATE listings SET description = 'Ask Wren de la Tallow.' WHERE url = ?", (ROW.url,)
    )
    conn.commit()
    assert blank_opted_out(conn) == 1
    held = [row[0] for row in conn.execute("SELECT description FROM listings ORDER BY url")]
    assert held == ["", PLAIN]
    assert blank_opted_out(conn) == 0


def test_without_the_key_nothing_from_the_web_is_saved_and_the_users_own_text_is_kept(
    conn, monkeypatch, tmp_path
):
    """There is no telling whom it names. Once the key is back, the next refresh fills it in."""
    opt_out_person(conn, WREN)
    monkeypatch.delenv(SUPPRESSION_KEY_ENV)
    monkeypatch.setenv("MEDICI_KEYS_DIR", str(tmp_path / "no-keys"))
    assert not OptOuts.load(conn).can_tell
    assert save(conn, PLAIN) is None
    assert save(conn, PLAIN, source="pasted", url="https://jobs.example.test/3") == PLAIN
    assert blank_opted_out(conn) == 0
    monkeypatch.setenv(SUPPRESSION_KEY_ENV, KEY)
    assert save(conn, PLAIN) == PLAIN


def test_with_no_opt_outs_no_key_is_needed(conn, monkeypatch, tmp_path):
    monkeypatch.delenv(SUPPRESSION_KEY_ENV)
    monkeypatch.setenv("MEDICI_KEYS_DIR", str(tmp_path / "no-keys"))
    assert OptOuts.load(conn).can_tell
    assert save(conn, PLAIN) == PLAIN


def test_nothing_about_the_person_is_logged(conn, caplog, capfd):
    caplog.set_level("DEBUG")
    opt_out_person(conn, WREN)
    save(conn, "Ask Wren de la Tallow.")
    assert "allow" not in caplog.text + "".join(capfd.readouterr()) + repr(OptOuts.load(conn))


def test_a_long_or_hostile_text_takes_little_time(conn):
    opt_out_person(conn, WREN)
    outs = OptOuts.load(conn)
    started = time.monotonic()
    for text in ("word " * 4_000, "a" * 20_000, "a." * 10_000, "a@" * 10_000, "a/" * 10_000):
        assert not outs.named_in(text, "Oakmoss")
    assert time.monotonic() - started < 10


def test_an_expired_listing_is_not_needed_for_any_of_this(conn):
    opt_out_person(conn, WREN)
    save(conn, PLAIN)
    add_listings(conn, [], now=NOW + timedelta(days=30))
    assert blank_opted_out(conn) == 0


def test_the_app_can_write_while_descriptions_are_checked(conn, monkeypatch, tmp_path):
    """Checking hundreds of them takes seconds, and must not hold the database that long."""
    save(conn, "Ask Wren de la Tallow.")
    save(conn, PLAIN, url="https://jobs.example.test/2")
    insert_digests(conn, opt_out_digests(WREN, KEY.encode()))
    conn.commit()
    check = OptOuts.named_in
    other = connect(tmp_path / "medici.db")
    other.execute("PRAGMA busy_timeout = 0")
    wrote = []

    def slow(self, text, company):
        other.execute("INSERT INTO removed_listings VALUES (?)", (f"x{len(wrote)}",))
        other.commit()
        wrote.append(text)
        return check(self, text, company)

    monkeypatch.setattr(OptOuts, "named_in", slow)
    assert blank_opted_out(conn) == 1
    assert save(conn, PLAIN, url="https://jobs.example.test/4") == PLAIN
    assert len(wrote) == 3
    other.close()


def test_someone_who_opts_out_during_the_check_counts_too(conn, monkeypatch, tmp_path):
    check, other, done = OptOuts.named_in, connect(tmp_path / "medici.db"), []

    def meanwhile(self, text, company):
        found = check(self, text, company)
        if not done:
            done.append(True)
            opt_out_person(other, WREN)
        return found

    opt_out_person(conn, PersonKey(name="Someone Else", company="Fernhill"))
    monkeypatch.setattr(OptOuts, "named_in", meanwhile)
    assert save(conn, "Ask Wren de la Tallow.") == ""
    assert save(conn, PLAIN, url="https://jobs.example.test/5") == PLAIN
    other.close()


def test_a_listing_says_that_its_description_was_left_out(conn):
    """So that the app can say why there is none. A listing that never had one says nothing."""
    opt_out_person(conn, WREN)
    save(conn, "Ask Wren de la Tallow.")
    save(conn, None, url="https://jobs.example.test/2")
    save(conn, PLAIN, url="https://jobs.example.test/3")
    told = {row.raw.url[-1]: row.description_left_out for row in list_live(conn, now=NOW)}
    assert told == {"1": True, "2": False, "3": False}
