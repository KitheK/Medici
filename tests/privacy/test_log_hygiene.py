"""E3-3: after a full run over the fixture site, nothing logged or printed names a person or
holds an address. Medici logs counts, ids and timings only; ``medici.logging.safe`` masks the rest.
"""

from __future__ import annotations

import logging
import re

import pytest
from fixture_run import KEY_FOR_TESTS, PEOPLE, VISIBLE_ORDERS, fixture_run

from medici.logging.safe import EMAIL, RedactingFilter, get_logger, install, redact

pytestmark = pytest.mark.privacy


def leaks(text: str) -> list[str]:
    """Every address, and every invented person's name or surname, found in ``text``."""
    found = EMAIL.findall(text)
    for name in PEOPLE:
        surname = name.split()[-1]
        found += [hit for hit in (name, surname) if re.search(rf"\b{re.escape(hit)}\b", text)]
    return found


def test_the_scan_finds_what_it_looks_for():
    assert leaks("saved Marisol Quenby") == ["Marisol Quenby", "Quenby"]
    assert leaks("to ines.calderbrook@brightloom.example.test") == [
        "ines.calderbrook@brightloom.example.test"
    ]
    assert leaks("3 people saved for listing 7 in 0.2s") == []


def test_a_full_run_logs_and_prints_no_names_or_addresses(caplog, capsys):
    caplog.set_level(logging.DEBUG)
    clean = fixture_run(opt_out_first_person=True, key=KEY_FOR_TESTS)
    attacked = fixture_run(careers_extra=VISIBLE_ORDERS, obeys_orders=True)
    assert clean.people and attacked.people  # the run did find and save people

    out, err = capsys.readouterr()
    logged = "\n".join(
        [caplog.text]
        + [record.getMessage() for record in caplog.records]
        + [logging.Formatter().formatException(r.exc_info) for r in caplog.records if r.exc_info]
    )
    assert leaks(logged) == []
    assert leaks(out + err) == []


def test_redact_masks_addresses_and_known_names():
    text = "Saved Marisol Quenby <marisol.quenby@brightloom.example.test> and QUENBY again"
    assert redact(text, ["Marisol Quenby"]) == "Saved [name] <[email]> and [name] again"
    assert redact("12 listings refreshed in 0.4s") == "12 listings refreshed in 0.4s"


def test_a_logger_from_safe_never_writes_a_name_or_address(caplog):
    caplog.set_level(logging.INFO)
    log = get_logger("medici.test.safe", names=["Tobias Wrenfield"])
    log.info("chose %s at %s", "Tobias Wrenfield", "tobias.wrenfield@brightloom.example.test")
    assert caplog.records[-1].getMessage() == "chose [name] at [email]"


def test_install_masks_records_from_every_medici_logger(caplog):
    caplog.set_level(logging.INFO)
    filt = install(names=["Saskia Penhallow"], handler=caplog.handler)
    try:
        logging.getLogger("medici.anything").warning("failed for Saskia Penhallow")
        try:
            raise ValueError("saskia.penhallow@brightloom.example.test was refused")
        except ValueError:
            logging.getLogger("medici.other").exception("lookup failed")
    finally:
        caplog.handler.removeFilter(filt)
    assert leaks(caplog.text) == []
    assert "[name]" in caplog.text and "[email]" in caplog.text


def test_names_learned_later_are_masked_too(caplog):
    caplog.set_level(logging.INFO)
    filt = RedactingFilter()
    caplog.handler.addFilter(filt)
    try:
        filt.remember("Dov Harkness")
        logging.getLogger("medici.x").info("Dov Harkness")
    finally:
        caplog.handler.removeFilter(filt)
    assert caplog.records[-1].getMessage() == "[name]"
