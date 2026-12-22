# Editable resume

Issues: E12-2. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Let the user change the resume and see what is not in their facts.

## Produce

- `edit.py` and `check.py`.

## Rules for this area

- The user's own edits are allowed with a warning. Model output still has to pass the strict validator.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fake clients; never the live web or a real model in tests.
