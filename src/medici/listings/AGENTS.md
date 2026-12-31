# Listing store

Issues: E10-1, E5-6, E14-7, E14-8, E15-5, E15-8, E3-7, E3-8, E11-3. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Keep live listings and everything linked to them, and delete it all on time.

## Produce

- `models.py`, `schema.py` (own tables, created by `init_listings`) and `store.py`, as in `docs/workstreams.md`.
- `optouts.py`: whether a text names someone who opted out, asked of the keyed hashes.

## Rules for this area

- Life is 14 days from `added_at`. Reads never return an expired listing, even before cleanup runs.
- After removal keep only a hash of the listing key, so it does not come back.
- A description is saved through `add_listings` only: it blanks one that names someone who opted out. Blank, unlike NULL, is
  never filled in or read again.
- Never log a name or an email.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fake clients; never the live web or a real model in tests.
