# Key store

Issues: E15-4, E15-8. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Keep the user's own keys on this computer and give them to the code that needs them.

## Rules for this area

- No answer, log line, error or repr may hold any part of a key.
- Windows: encrypt with DPAPI for the account. Elsewhere: a file only its owner can read. Never the
  database, never the repository, never the download.
- A key set in the terminal wins.
- The opt-out key is created once and never shown, replaced or removed.
- Local use only. Hosted accounts are E13-1.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fakes; never the live web, a real model or a real key in tests.
