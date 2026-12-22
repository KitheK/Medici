# Backups and monitoring

Issues: E13-4, E13-5. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Keep Medici's data safe and show when something goes wrong.

## Rules for this area

- Backups are encrypted and age out on the same retention rules as the live data; an opt-out reaches them.
- Monitoring shows errors, refresh failures and model spend, never names, emails or page text.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use `fixtures/` and fakes; never the live web, a real model or a real payment in tests.
