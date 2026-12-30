# Refresh

Issues: E10-4, E14-3, E14-7, E10-5, E3-7. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Run every source once a day.

## Produce

- `run.py`, `__main__.py` (which sources, in which order) and `schedule.py` (prints the Windows Task Scheduler and cron commands).

## Rules for this area

- Never installs a schedule itself: the user runs the printed command.
- No personal data in the run report.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fake clients; never the live web or a real model in tests.
