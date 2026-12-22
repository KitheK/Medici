# Sign-in screens

Issues: E13-1. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

The sign-up, sign-in and sign-out screens in the browser.

## Rules for this area

- Same rules as `web/AGENTS.md`: no third-party fetches, text only through `h()`.
- Never keep a password in local storage.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use `fixtures/` and fakes; never the live web, a real model or a real payment in tests.
