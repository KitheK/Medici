"""``install()`` for a whole process, and the names it is told about."""

from __future__ import annotations

import io
import logging
import sqlite3
from datetime import UTC, datetime

import pytest

from medici.listings.models import ListingPerson, RawListing
from medici.listings.store import add_listings, init_listings, list_live, save_facts, save_people
from medici.logging.names import saved_names
from medici.logging.safe import install
from medici.resume.schema.facts import ContactFact, UserFacts
from medici.store.contacts import save_contact
from medici.store.db import connect, init_schema

pytestmark = pytest.mark.privacy

NAME = "Tobias Wrenfield"
ADDRESS = "tobias.wrenfield@brightloom.example.test"


@pytest.fixture
def written():
    """A logger with a handler of its own, and what that handler wrote. Undoes ``install()``."""
    factory = logging.getLogRecordFactory()
    out = io.StringIO()
    log = logging.getLogger("thirdparty.safe-test")
    handler = logging.StreamHandler(out)
    log.addHandler(handler)
    log.propagate = False
    yield log, out
    log.removeHandler(handler)
    log.propagate = True
    logging.setLogRecordFactory(factory)


def test_install_masks_handlers_it_was_never_shown(written):
    log, out = written
    install(names=[NAME])
    log.warning("chose %s at %s", NAME, ADDRESS)
    assert out.getvalue() == "chose [name] at [email]\n"


def test_a_badly_formed_record_is_neither_shown_nor_an_error(written, capsys):
    log, out = written
    install()
    log.warning("%d people", f"{NAME} {ADDRESS}")
    assert out.getvalue() == "[unreadable log message]\n"
    assert capsys.readouterr().err == ""


def test_a_name_learned_while_running_is_masked(written):
    log, out = written
    found: list[str] = []
    install().names_from(lambda: found)
    log.warning("before %s", NAME)  # the limit: a name nobody told the mask about is not known
    found.append(NAME)
    log.warning("after %s", NAME)
    found.clear()
    log.warning("deleted %s", NAME)
    assert out.getvalue() == f"before {NAME}\nafter [name]\ndeleted [name]\n"


def test_names_that_cannot_be_read_do_not_stop_the_log(written):
    log, out = written

    def broken():
        raise OSError(NAME)

    install(names=[NAME]).names_from(broken)
    log.warning("chose %s at %s", NAME, ADDRESS)
    assert out.getvalue() == "chose [name] at [email]\n"


def test_a_reader_that_logs_does_not_loop(written):
    log, out = written

    def chatty():
        log.warning("reading %s", ADDRESS)
        return [NAME]

    install().names_from(chatty)
    log.warning("chose %s", NAME)
    assert out.getvalue() == "reading [email]\nchose [name]\n"


def test_saved_names_are_the_people_found_the_contacts_and_the_user(tmp_path):
    path = tmp_path / "medici.db"
    conn = connect(path)
    init_schema(conn)
    init_listings(conn)
    save_contact(
        conn,
        owner_id="me",
        name=NAME,
        company="Brightloom",
        role_text="Engineer",
        source_url="https://brightloom.example.test/team",
        excerpt=f"{NAME}, Engineer",
        saved=True,
        now=datetime.now(UTC),
        identifier=NAME,
        suppression_key=b"k" * 32,
    )
    now = datetime.now(UTC)
    url = "https://jobs.example.test/1"
    add_listings(conn, [RawListing("simplify", "Brightloom", "Intern", url, (), None)], now=now)
    found = ListingPerson(
        id=None,
        name="Dov Harkness",
        role_text="Engineer",
        label="team",
        confidence="high",
        source_url="https://brightloom.example.test/team",
        excerpt="Dov Harkness, Engineer",
        company_confirmed=True,
        email=None,
        email_alternate=None,
        email_sources=(),
        no_guess_reason="no examples",
    )
    save_people(conn, list_live(conn, now=now)[0].id, [found], now=now)
    save_facts(conn, UserFacts((), (), (), contact=ContactFact("Ines Calderbrook")))
    conn.commit()
    conn.close()
    assert saved_names(path) == {NAME, "Dov Harkness", "Ines Calderbrook"}


def test_a_missing_or_new_database_has_no_names_and_is_not_created(tmp_path):
    assert saved_names(tmp_path / "medici.db") == set()
    assert list(tmp_path.iterdir()) == []
    connect(tmp_path / "medici.db").close()
    assert saved_names(tmp_path / "medici.db") == set()


def test_a_locked_database_is_a_failure_not_an_empty_answer(tmp_path):
    """It stops at the first wait, so one log line never waits once for each table."""
    path = tmp_path / "medici.db"
    writer = connect(path)
    init_schema(writer)
    writer.commit()
    writer.execute("BEGIN EXCLUSIVE")
    with pytest.raises(sqlite3.OperationalError, match="locked"):
        saved_names(path)
    writer.close()


def test_what_the_mask_cannot_know(written):
    """The documented limits. If one of these starts being masked, update the progress note."""
    log, out = written
    install(names=["Bo Li", NAME])
    log.warning("Dov Harkness; Li; t.wrenfield%40brightloom.example.test")
    assert out.getvalue() == "Dov Harkness; Li; t.[name]%40brightloom.example.test\n"
