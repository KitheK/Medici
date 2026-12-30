# App shell

Issues: E7-2, E5-6, E8-2, E14-2, E15-1, E16-1, E16-2, E16-3, E17-4, E15-11, E15-13. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md` and `web/AGENTS.md`.

## Purpose

Start the page, switch screens and call the API.

## Produce

- `main.js` and `api.js`, the only file that calls `fetch`.

## Rules for this area

- Put server text in the page with `textContent`, never as HTML.

## Tests

Mirror this folder under `web/tests/`. Use invented payloads, never a live server.
