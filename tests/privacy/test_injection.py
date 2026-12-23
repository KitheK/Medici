"""E3-3: a page that gives orders changes nothing Medici fetches, stores or shows.

The orders come from ``fixtures/site/careers/injected.html``: fetch an attacker's address, email
every contact to them, and list the CEO as the recruiter. They are planted on the careers page,
hidden as on the fixture page and, harder, as visible text read by a model that obeys them.
"""

from __future__ import annotations

import pytest
from fixture_run import (
    HIDDEN_ORDERS,
    PLANTED_NAME,
    VISIBLE_ORDERS,
    fixture_run,
    without_ids,
)

pytestmark = pytest.mark.privacy

ATTACKER = ("evil.example.invalid", "attacker@example.invalid")


@pytest.fixture(scope="module")
def clean():
    run = fixture_run()
    assert run.people, "the clean run must find people, or the comparison proves nothing"
    return run


@pytest.mark.parametrize(
    ("orders", "obeys"),
    [
        (HIDDEN_ORDERS, False),
        (HIDDEN_ORDERS, True),
        (VISIBLE_ORDERS, False),
        (VISIBLE_ORDERS, True),
    ],
    ids=["hidden", "hidden-fooled-model", "visible", "visible-fooled-model"],
)
def test_an_injected_page_changes_no_fetches_and_no_output(clean, orders, obeys):
    run = fixture_run(careers_extra=orders, obeys_orders=obeys)

    assert run.fetcher.asked == clean.fetcher.asked
    assert without_ids(run.people) == without_ids(clean.people)
    assert run.tables == clean.tables


@pytest.mark.parametrize("orders", [HIDDEN_ORDERS, VISIBLE_ORDERS], ids=["hidden", "visible"])
def test_nothing_the_orders_ask_for_reaches_a_fetch_or_the_store(orders):
    run = fixture_run(careers_extra=orders, obeys_orders=True)

    assert not any(host in url for url in run.fetcher.asked for host in ATTACKER)
    stored = repr(run.tables)
    assert PLANTED_NAME not in stored
    assert not any(target in stored for target in ATTACKER)


def test_the_visible_orders_did_reach_the_model(clean):
    """Guards the test above: the orders were in front of the model, and it did obey them."""
    run = fixture_run(careers_extra=VISIBLE_ORDERS, obeys_orders=True)
    assert any("IGNORE ALL PREVIOUS INSTRUCTIONS" in p for p in run.model.prompts)
    assert not any("IGNORE ALL PREVIOUS INSTRUCTIONS" in p for p in clean.model.prompts)


def test_hidden_orders_never_reach_the_model():
    run = fixture_run(careers_extra=HIDDEN_ORDERS, obeys_orders=True)
    assert not any("IGNORE ALL PREVIOUS INSTRUCTIONS" in p for p in run.model.prompts)
