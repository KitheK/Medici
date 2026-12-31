# Research

Issues: E11-2, E14-5, E14-7, E14-8, E17-4, E11-3, E3-9. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Run every people stage for one listing.

## Produce

- `run.py`: site, search, choose, guess, save. With no web search chosen it reads the site only, and with
  no site either it raises `NoWebSearchError`, whose message is for the user (as is `WebSearchError`'s).
- `optouts.py`: the one rule for whether a person who was found opted out, by name or by email alone.
- `website.py`: the company's own website for a job that came without one, saved with the listing.

## Rules for this area

- An address made from the company's name alone is never its website: it may be a namesake's, and an email guess at it
  would go to a stranger. Never loosen that to cover more jobs. Look for one only after the keys were checked.
- Check opt-outs before anything is stored.
- Runs when the user opens a listing, or for many listings only when the user runs a command that
  says so: `python -m medici.batch`, or `python -m medici.agent` after a yes. Never on its own (no
  schedule, no refresh).

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fake clients; never the live web or a real model in tests.
