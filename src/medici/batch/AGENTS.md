# Batch runner and report

Issues: E9-1, E9-3, E14-4, E14-7, E17-4, E11-3. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Process many postings with per-host limits and a budget cap.

## Produce

- `runner.py`: run N postings, 1 request per second per host, stop at the budget cap.
- `__main__.py`: `python -m medici.batch --budget 2.50` researches the live listings that have nobody
  yet and prints the run report (`--limit`, `--again`, `--db`).
- `command.py`: the cap, key and database checks shared with `python -m medici.agent`.
- `report/`: per-batch tokens, cost and failures.

## Rules for this area

- Budget cap is enforced in code. A command never has a default cap, and says the cap is Medici's
  own estimate, not the real bill.
- Name a missing key before anything is fetched. Never print a key's value.
- Same privacy rules as single runs; logs stay clean.

## Neighbours

- Uses: crawl, model
- Used by: agent

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use `fixtures/` and the fake model client; never the live web or a real model in tests.
