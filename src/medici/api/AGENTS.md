# API endpoints

Issues: E7-1, E5-6, E13-1, E8-2, E14-1, E14-2, E14-7, E14-8, E15-1, E15-10, E16-1, E16-2, E16-3, E17-4, E15-11, E15-12, E15-13, E3-8. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

The contract between the Python core and the web review screen.

## Produce

- `app.py`: standard-library HTTP server on 127.0.0.1 that also serves `web/`. `python -m medici.api` starts it.
- `schemas.py`: review payload models (contacts with source and confidence, email guess with label, resume diff).
- `logos.py`, `keys.py`, `providers.py`, `profile.py`, `data.py`: one part of the API each, with its own `ROUTES`.
- Contract tests that pin the payload shape.

## Rules for this area

- No endpoint sends anything anywhere.
- Every contact in the payload has a source URL and confidence.
- Payload changes need a contract-test update and a note for the web agents.

## Neighbours

- Uses: scoring, email, resume, network, optout
- Used by: web

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use `fixtures/` and the fake model client; never the live web or a real model in tests.
