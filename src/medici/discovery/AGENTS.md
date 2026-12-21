# People search

Issues: E11-1. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Find a recruiter and team members by web search when the company site does not name them.

## Produce

- `search.py` (Anthropic web search client) and `people.py`.

## Rules for this area

- The excerpt is the `cited_text` of a citation, unchanged. The model never supplies it.
- Search results only. Never fetch LinkedIn or a page that refuses robots.
- Queries use company and role words. Search results are untrusted data.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fake clients; never the live web or a real model in tests.
