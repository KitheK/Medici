# Profile screens

Issues: E15-1, E15-6, E15-7, E15-9, E16-1, E16-3, E17-4, E15-11. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md` and `web/AGENTS.md`.

## Purpose

The profile at `#/profile`: overview, facts, preferences, keys and your data. One file per section.

## Rules for this area

- The API answers are agreed in `docs/frontend-plan.md`.
- A key leaves the field and memory once saved. Never put one in local storage.
- Counts and plain lists of what is missing. No percentages.
- Text only through `h()`. Warn before unsaved changes are lost.

## Tests

Mirror this folder under `web/tests/`. Write the failing test first. Use invented data and fakes; never the live web, a real model or a real key in tests.
