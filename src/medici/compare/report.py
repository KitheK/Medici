"""What is shown and kept: counts for everyone, and one private page with the people."""

from __future__ import annotations

import html
from collections.abc import Mapping, Sequence

from medici.batch.budget import Usage
from medici.compare.run import Result, Writing
from medici.model.providers import PROVIDERS
from medici.posting import Posting

UNFINISHED = "this run is still going, or was stopped before its end."

_WHY = {
    "proposed": "People proposed",
    "suggestable": "  passed the checks",
    "not_named": "  dropped: not named in the quote",
    "other_company": "  dropped: other company",
    "role_not_found": "  dropped: role not in the source",
    "address_in_quote": "  dropped: email address in the quote",
    "may_have_left": "  dropped: may have left",
    "not_a_full_name": "  dropped: not a full name",
    "unreadable_answer": "Answers that could not be read",
}


def _mean(values: Sequence[float]) -> str:
    return f"{sum(values) / len(values):.0f} s" if values else "-"


def counts(results: Sequence[Result], spent: Mapping[str, Usage]) -> str:
    """A table with one column for each provider. No person, posting or quote is in it."""
    table: list[list[str]] = [["", *(PROVIDERS[one.provider].label for one in results)]]

    def add(label: str, value: object) -> None:
        table.append([label, *(str(value(one)) for one in results)])  # type: ignore[operator]

    def searched(show: object) -> object:
        return lambda one: show(one) if one.searched else "cannot"  # type: ignore[operator]

    add("Postings searched", searched(lambda one: len(one.rows)))
    add("With a recruiter", searched(lambda one: sum(row.recruiter for row in one.rows)))
    add("With anyone", searched(lambda one: sum(row.shown > 0 for row in one.rows)))
    add("Failed", searched(lambda one: sum(bool(row.problem) for row in one.rows)))
    add("Time for each", searched(lambda one: _mean([row.seconds for row in one.rows])))
    for key, label in _WHY.items():
        add(label, searched(lambda one, k=key: one.why[k]))
    for what in ("email", "resume"):

        def written(one: Result, kept: str = f"{what}s") -> Writing:
            return getattr(one, kept)

        add(
            f"{what.capitalize()}s that passed",
            lambda one, w=written: f"{w(one).passed} of {w(one).total()}",
        )
        add(f"  {what}s refused", lambda one, w=written: w(one).refused)
        add(f"  {what}s failed", lambda one, w=written: w(one).failed)
        for kind in sorted({kind for one in results for kind in written(one).reasons}):
            add(f"    {what}: {kind}", lambda one, w=written, k=kind: w(one).reasons[k])
    add("Time writing", lambda one: f"{one.writing_seconds:.0f} s")
    add("Web searches", lambda one: spent[one.provider].searches)
    add("Estimated cost", lambda one: f"US${spent[one.provider].cost:.2f}")
    widths = [max(len(row[n]) for row in table) for n in range(len(table[0]))]
    lines = [
        "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        for row in table
    ]
    for one in results:
        label = PROVIDERS[one.provider].label
        if one.stopped:
            lines.append(f"{label} stopped at its share of the cost cap.")
        for problem in dict.fromkeys(row.problem for row in one.rows if row.problem):
            times = sum(row.problem == problem for row in one.rows)
            lines.append(f"{label} failed {times} times: {problem}")
    return "\n".join(lines) + "\n"


def private_page(
    postings: Sequence[Posting], results: Sequence[Result], *, finished: bool = True
) -> str:
    """The people each provider found, with the source to check. Names real people."""
    e = html.escape
    parts = [
        '<!doctype html><meta charset="utf-8"><title>Private: delete when done</title>',
        "<h1>Who each provider found</h1><p>Private: this names real people. Check each against"
        " its source, then delete this file. Every one is a guess; nobody was contacted.</p>",
    ]
    if not finished:
        parts.append(f"<p><b>Unfinished: {UNFINISHED}</b></p>")
    for number, posting in enumerate(postings):
        parts.append(f"<h2>{number + 1}. {e(posting.company or '')}: {e(posting.title or '')}</h2>")
        for one in results:
            if not one.searched:
                continue
            parts.append(f"<h3>{e(PROVIDERS[one.provider].label)}</h3>")
            if number >= len(one.rows):
                parts.append("<p>Not searched.</p>")
                continue
            parts += [
                f"<p><b>{e(p.contact.name)}</b>, {e(p.contact.role_text)} (suspected {p.label},"
                f" {p.confidence} confidence, not confirmed by the company)"
                f" {_link(p.contact.source_url)}"
                f"<br><q>{e(p.contact.excerpt)}</q></p>"
                for p in one.rows[number].people
            ] or ["<p>Nobody.</p>"]
    return "\n".join(parts)


def _link(url: str) -> str:
    safe = html.escape(url)
    return f'<a href="{safe}">source</a>' if url.startswith(("https://", "http://")) else safe
