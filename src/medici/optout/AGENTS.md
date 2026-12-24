# Opt-out

Issues: E3-4, E3-5, E12-4, E14-7, E14-8. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Let a person ask not to appear, and make that stick.

## Produce

- `service.py`: `opt_out_person(PersonKey)` stores HMACs in the suppression table and deletes that
  person's contacts, saved or not, for every owner. `is_person_suppressed(PersonKey)` checks.
- `routes.py`: opt-out endpoint handler (wired by the API in E7-1).

## Rules for this area

- A suppressed person never appears in any output, including saved lists (E6-3 tests the cascade).
- Never echo the identifier back in logs.
- A name without a company is refused (`ValueError`): it would also fit namesakes elsewhere.
- Checking a name with no company errs on the side of hiding: it matches any opt-out by that name.

## Neighbours

- Uses: store
- Used by: network, api

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use `fixtures/` and the fake model client; never the live web or a real model in tests.
