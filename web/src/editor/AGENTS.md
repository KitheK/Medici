# Email and resume editor

Issues: E12-3, E5-5, E5-8. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md` and `web/AGENTS.md`.

## Purpose

Edit the draft email and resume in the browser.

## Produce

- `index.js`, exporting `mountEditor` as in `docs/workstreams.md`.

## Rules for this area

- Copy and download only. No send button.
- Never lose typed text: save as the user edits and say when saving fails.

## Tests

Mirror this folder under `web/tests/`. Use invented payloads, never a live server.
