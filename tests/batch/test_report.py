"""E9-3: a run report shows tokens, cost and failures per batch, with ids and counts only."""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal

import pytest
from batch_fixture import NOW, PEOPLE, OneSearch, Rig, database

from medici.batch.budget import Budget, Usage
from medici.batch.report import build_report, save_report, to_json, to_table
from medici.batch.runner import BatchResult, ListingRun, run_batch
from medici.logging.safe import EMAIL
from medici.model.client import ModelError

A = Usage(model_calls=4, searches=2, input_tokens=1200, output_tokens=300, cost=Decimal("0.0042"))
B = Usage(model_calls=1, searches=0, input_tokens=100, output_tokens=0, cost=Decimal("0.0005"))
RESULT = BatchResult(
    runs=(
        ListingRun(7, "done", people=3, usage=A, seconds=12.5),
        ListingRun(8, "failed", usage=B, seconds=1.0, error="ModelError"),
        ListingRun(9, "stopped", usage=B, seconds=2.0),
        ListingRun(10, "skipped"),
    ),
    usage=A + B + B,
    seconds=15.5,
    stopped="budget",
)


def test_the_report_shows_the_batch_totals_from_the_runner():
    report = build_report(RESULT, budget=Budget("0.01", spent=RESULT.usage))
    totals = report["batch"]
    assert totals["listings"] == 4
    assert totals["done"] == 1 and totals["failed"] == 1
    assert totals["stopped"] == 1 and totals["skipped"] == 1
    assert totals["stopped_because"] == "budget"
    assert totals["people_saved"] == 3
    assert totals["model_calls"] == 6 and totals["searches"] == 2
    assert totals["input_tokens"] == 1400 and totals["output_tokens"] == 300
    assert totals["cost_usd"] == "0.0052"  # exact: money is never a float
    assert totals["seconds"] == 15.5
    assert totals["budget_usd"] == "0.01" and totals["budget_left_usd"] == "0.0048"
    assert totals["estimated"] == ["input_tokens", "output_tokens", "cost_usd"]


def test_the_report_lists_each_failure_by_listing_id_and_error_kind():
    report = build_report(RESULT)
    assert report["failures"] == [{"listing_id": 8, "error": "ModelError"}]
    assert "budget_usd" not in report["batch"]


def test_the_report_has_a_row_per_listing():
    rows = build_report(RESULT)["listings"]
    assert [row["listing_id"] for row in rows] == [7, 8, 9, 10]
    assert rows[0] == {
        "listing_id": 7,
        "status": "done",
        "people": 3,
        "model_calls": 4,
        "searches": 2,
        "input_tokens": 1200,
        "output_tokens": 300,
        "cost_usd": "0.0042",
        "seconds": 12.5,
        "error": None,
    }


def test_the_json_round_trips_and_the_file_is_written(tmp_path):
    report = build_report(RESULT)
    assert json.loads(to_json(report)) == report
    path = save_report(report, tmp_path / "runs" / "batch.json")
    assert json.loads(path.read_text(encoding="utf-8")) == report


def test_the_table_shows_tokens_cost_and_failures():
    table = to_table(build_report(RESULT, budget=Budget("0.01", spent=RESULT.usage)))
    assert "Listings 4: 1 done, 1 failed, 1 stopped, 1 skipped (stopped: budget)" in table
    assert "Tokens (estimated): 1,400 in, 300 out" in table
    assert "Cost (estimated): $0.0052 of a $0.01 cap, $0.0048 left" in table
    assert "Failures: listing 8 (ModelError)" in table
    lines = table.splitlines()
    header = next(line for line in lines if line.startswith("listing"))
    assert header.split() == [
        "listing",
        "status",
        "people",
        "calls",
        "searches",
        "tokens_in",
        "tokens_out",
        "cost",
        "seconds",
    ]
    assert any(line.split()[:2] == ["7", "done"] for line in lines)


def test_a_batch_with_no_failures_says_so():
    clean = replace(RESULT, runs=RESULT.runs[:1], usage=A, stopped=None)
    table = to_table(build_report(clean))
    assert "Failures: none" in table
    assert "(stopped" not in table


def test_an_error_that_is_not_a_class_name_is_not_copied():
    """The runner records class names only. Anything else could quote a page, so it is masked."""
    leaky = replace(
        RESULT, runs=(ListingRun(5, "failed", error="Marisol Quenby <m.q@x.example.test>"),)
    )
    report = build_report(leaky)
    assert report["failures"] == [{"listing_id": 5, "error": "error"}]
    assert report["listings"][0]["error"] == "error"


@pytest.mark.privacy
def test_a_report_of_a_real_batch_names_nobody():
    conn, ids = database(12)
    try:
        rig = Rig(search=OneSearch())

        class Failing:
            def search(self, prompt, *, max_searches):  # noqa: ARG002
                raise ModelError("web search failed for Marisol Quenby")

        def tools_for(conn_, posting):
            tools = rig.make_tools(conn_, posting)
            return replace(tools, search=Failing()) if posting.title.endswith(" 1") else tools

        budget = Budget("0.08")
        result = run_batch(
            conn,
            ids,
            now=NOW,
            budget=budget,
            make_tools=tools_for,
            make_fetcher=rig.make_fetcher,
            clock=rig.clock,
        )
        assert result.count("done") > 0 and result.count("failed") == 1
        report = build_report(result, budget=budget)
        text = to_json(report) + to_table(report)
        assert EMAIL.findall(text) == []
        for name in PEOPLE:
            assert name not in text and name.split()[-1] not in text
    finally:
        conn.close()


def test_a_one_word_error_that_is_not_an_exception_name_is_not_copied():
    run = ListingRun(5, "failed", error="Marisol")
    report = build_report(replace(RESULT, runs=(run,)))
    assert report["failures"] == [{"listing_id": 5, "error": "error"}]


def test_money_is_never_written_in_exponent_form():
    tiny = Usage(model_calls=1, cost=Decimal("4E-7"))
    report = build_report(
        replace(RESULT, runs=(ListingRun(1, "done", usage=tiny),), usage=tiny),
        budget=Budget("1E-6", spent=tiny),
    )
    assert report["batch"]["cost_usd"] == "0.0000004"
    assert report["batch"]["budget_left_usd"] == "0.0000006"
    assert report["listings"][0]["cost_usd"] == "0.0000004"
