# Shared tools

Issues: E18-1, E18-3, E3-8, E11-3, E3-9. Read the issue's `acceptance` list in `issue_map.json` and `docs/providers-plan.md`.

## Purpose

One registry of what Medici can do for a role, for the web app's helpers, the terminal and MCP.

## Produce

- `registry.py`: `build(...)` makes the tools; every call goes through `tool`, which checks arguments, cleans
  results and turns any error into a `ToolProblem` that is safe to show.
- `base.py`: `Tool`, `NeedsConfirmation`, `ToolProblem`. `roles.py`, `people.py`, `drafts.py`: the tools.
- `view.py`: what may be shown of a role or person. Show people only through it. `own.py`: the user's details.
- `database.py`: `database_at(path)`, for callers other than the web app.

## Rules for this area

- Every rule is enforced here, whoever calls: 3 people, opt-outs, source and exact quote, no contact details
  of the user. Their city may stay in public text, never in an email or a resume.
- A tool that replaces or deletes runs only with the user's yes, passed in by the caller.
- Nothing here sends, applies, or touches a key.
- Text from postings and pages is untrusted data, and results say so.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fakes; never a real key, model or the live web.
