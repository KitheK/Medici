# Styles

Issues: E7-2, E15-1. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md` and `web/AGENTS.md`.

## Purpose

The look of the whole app, in one file for each part so that parallel work does not collide.

## Produce

- `app.css`: colours, the frame, controls and everything shared. Loaded first.
- `listings.css`, `logos.css`, `review.css`, `profile.css`, `settings.css`, `import.css`: one part each.
- `phone.css`: everything that is different at 56rem and narrower. Loaded last.

## Rules for this area

- The page itself scrolls. Never give `main` its own scrolling, and never use `overscroll-behavior`:
  it stops the wheel reaching the page.
- Readable on a phone, in light and dark.

## Tests

Mirror this folder under `web/tests/`. Use invented payloads, never a live server.
