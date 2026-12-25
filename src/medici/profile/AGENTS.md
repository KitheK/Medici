# Profile data

Issues: E15-5, E15-8, E15-9, E5-9. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

The user's own profile: facts, preferences, what is missing, the download and deletion.

## Rules for this area

- Name, email, phone, city, links and preferences never reach a model.
- Facts saved by an older version always load.
- Deleting everything keeps opt-outs and their key. The download never holds a key.
- Never ask for a sensitive detail such as age, gender or a work permit.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fakes; never the live web, a real model or a real key in tests.
