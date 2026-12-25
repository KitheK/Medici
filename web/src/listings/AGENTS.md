# Listings screen

Issues: E7-2, E15-2, E16-1, E16-2, E16-3. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md` and `web/AGENTS.md`.

## Purpose

Browse, search and filter live listings, and paste a job in.

## Produce

- `listings.js`.

## Rules for this area

- Show when each listing will be removed.
- Draw 15 roles at first; "Show more" adds 15. Search, filters and order cover every role.
- Never redraw a row that has not changed, so the focus and the place in the list stay.
- Rows stay short: the link to the original posting is on the role's own page.

## Tests

Mirror this folder under `web/tests/`. Use invented payloads, never a live server.
