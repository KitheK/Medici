# Job-board aggregator

Issues: E10-3, E14-7, E10-5. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Collect Canadian tech internships and co-ops straight from public job-board feeds.

## Produce

- `companies.py` (company slugs from listing links), one adapter per board, `aggregate.py`.

## Rules for this area

- Hard limit of 200 roles.
- Similar in design to Riley-Dorrington/job-board-aggregator (MIT). Do not copy its `data/` company lists: they are CC BY-NC.
- Public feeds only. No bot-check bypass.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fake clients; never the live web or a real model in tests.
