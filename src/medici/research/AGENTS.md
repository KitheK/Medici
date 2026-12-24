# Research

Issues: E11-2, E14-7. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Run every people stage for one listing.

## Produce

- `run.py`: site, search, choose, guess, save.

## Rules for this area

- Check opt-outs before anything is stored.
- Runs when the user opens a listing, never for all listings at once.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fake clients; never the live web or a real model in tests.
