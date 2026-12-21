# Listing repositories

Issues: E10-2. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Turn the two public listing repositories into `RawListing` rows.

## Produce

- `simplify.py` (reads `listings.json`) and `canadian.py` (reads the README table).

## Rules for this area

- Store facts and the original link only. Neither repository has a licence, so copy no descriptions or files.
- Use small invented fixtures, never a copy of the real files.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fake clients; never the live web or a real model in tests.
