"""The job page is told that a job's text was left out, and nothing of the text (E3-8)."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from medici.api.schemas import listing_payload
from medici.listings.models import RawListing
from medici.listings.store import add_listings, init_listings, list_live
from medici.optout.service import opt_out_person
from medici.store.db import connect, init_schema
from medici.store.identity import PersonKey
from medici.store.suppression import SUPPRESSION_KEY_ENV

pytestmark = pytest.mark.privacy

NOW = datetime(2026, 12, 31, tzinfo=UTC)
ROW = RawListing("pasted", "Oakmoss", "Intern", "https://jobs.example.test/1", (), None)


@pytest.mark.parametrize(
    ("text", "left_out", "shown"),
    [("Ask Wren Tallow.", True, None), ("Ask Robin.", False, "Ask Robin."), (None, False, None)],
)
def test_the_answer_says_whether_the_text_was_left_out(monkeypatch, text, left_out, shown):
    monkeypatch.setenv(SUPPRESSION_KEY_ENV, "invented-opt-out-key-of-32-bytes-or-more")
    conn = connect(":memory:")
    init_schema(conn)
    init_listings(conn)
    opt_out_person(conn, PersonKey(name="Wren Tallow", company="Oakmoss"))
    add_listings(conn, [replace(ROW, description=text)], now=NOW)
    (listing,) = list_live(conn, now=NOW)
    answer = listing_payload(listing, now=NOW, contact_count=0, detail=True)
    assert (answer["description"], answer["description_left_out"]) == (shown, left_out)
    assert "Tallow" not in json.dumps(answer)
    conn.close()
