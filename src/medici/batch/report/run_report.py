"""The run report: tokens, cost and failures for one batch, as a table and as JSON.

Every number is read from the runner's ``BatchResult``; nothing is recomputed. The report holds
listing ids, statuses, counts, tokens, costs and seconds only: never a name, an address or page
text. An error is copied only when it is an exception class name, which is all the runner records.
Tokens and cost are the budget's estimates, and the report says so.

Money stays exact: costs are written as decimal strings, never floats.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any, get_args

from medici.batch.budget import Budget, Usage
from medici.batch.runner import BatchResult, ListingRun, Status

STATUSES: tuple[Status, ...] = get_args(Status)  # done, failed, stopped, skipped

ESTIMATED = ["input_tokens", "output_tokens", "cost_usd"]
MASKED_ERROR = "error"
# An exception class name, as the runner records it. A bare word, such as a first name, is not.
_CLASS_NAME = re.compile(r"[A-Z][A-Za-z0-9_]{0,58}(?:Error|Exception)")
_COLUMNS = (
    ("listing", "listing_id"),
    ("status", "status"),
    ("people", "people"),
    ("calls", "model_calls"),
    ("searches", "searches"),
    ("tokens_in", "input_tokens"),
    ("tokens_out", "output_tokens"),
    ("cost", "cost_usd"),
    ("seconds", "seconds"),
)

Report = dict[str, Any]


def _error(run: ListingRun) -> str | None:
    if run.error is None:
        return None
    return run.error if _CLASS_NAME.fullmatch(run.error) else MASKED_ERROR


def _money(amount: Decimal) -> str:
    """Exact, and never in exponent form ("4E-7")."""
    return format(amount, "f")


def _usage(usage: Usage) -> dict[str, Any]:
    return {
        "model_calls": usage.model_calls,
        "searches": usage.searches,
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "cost_usd": _money(usage.cost),
    }


def build_report(result: BatchResult, *, budget: Budget | None = None) -> Report:
    """The report as plain data. Pass the batch's ``budget`` to show the cap and what is left."""
    batch: dict[str, Any] = {"listings": len(result.runs)}
    batch.update({status: result.count(status) for status in STATUSES})
    batch["stopped_because"] = result.stopped
    batch["people_saved"] = sum(run.people for run in result.runs)
    batch.update(_usage(result.usage))
    batch["seconds"] = round(result.seconds, 3)
    if budget is not None:
        batch["budget_usd"] = _money(budget.limit)
        batch["budget_left_usd"] = _money(budget.remaining)
    batch["estimated"] = list(ESTIMATED)
    listings = [
        {
            "listing_id": run.listing_id,
            "status": run.status,
            "people": run.people,
            **_usage(run.usage),
            "seconds": round(run.seconds, 3),
            "error": _error(run),
        }
        for run in result.runs
    ]
    failures = [
        {"listing_id": row["listing_id"], "error": row["error"]}
        for row in listings
        if row["status"] == "failed"
    ]
    return {"batch": batch, "failures": failures, "listings": listings}


def to_json(report: Report) -> str:
    return json.dumps(report, indent=2, sort_keys=False) + "\n"


def save_report(report: Report, path: Path | str) -> Path:
    """Write the report as JSON, making the folder if needed. Returns the path written."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(to_json(report), encoding="utf-8")
    return target


def to_table(report: Report) -> str:
    """The report for a terminal: the batch totals, the failures, then a row per listing."""
    batch = report["batch"]
    counts = ", ".join(f"{batch[status]} {status}" for status in STATUSES)
    stopped = f" (stopped: {batch['stopped_because']})" if batch["stopped_because"] else ""
    cap = (
        f" of a ${batch['budget_usd']} cap, ${batch['budget_left_usd']} left"
        if "budget_usd" in batch
        else ""
    )
    failures = ", ".join(
        f"listing {row['listing_id']} ({row['error']})" for row in report["failures"]
    )
    lines = [
        f"Listings {batch['listings']}: {counts}{stopped}",
        f"People saved: {batch['people_saved']}",
        f"Model calls: {batch['model_calls']}, web searches: {batch['searches']}",
        f"Tokens (estimated): {batch['input_tokens']:,} in, {batch['output_tokens']:,} out",
        f"Cost (estimated): ${batch['cost_usd']}{cap}",
        f"Time: {batch['seconds']:.1f}s",
        f"Failures: {failures or 'none'}",
        "",
    ]
    rows = [[title for title, _key in _COLUMNS]]
    rows += [[_cell(row[key]) for _title, key in _COLUMNS] for row in report["listings"]]
    widths = [max(len(row[i]) for row in rows) for i in range(len(_COLUMNS))]
    lines += [
        "  ".join(cell.ljust(w) for cell, w in zip(row, widths, strict=True)).rstrip()
        for row in rows
    ]
    return "\n".join(lines) + "\n"


def _cell(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.1f}"
    return str(value)
