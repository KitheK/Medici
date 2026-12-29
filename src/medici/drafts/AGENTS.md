# Draft email

Issues: E12-1, E15-5, E17-7. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Write a short first draft the user edits.

## Produce

- `email.py` and `validate.py`.

## Rules for this area

- Never sends. Only the user's own facts.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fake clients; never the live web or a real model in tests.
