# Accounts and sign-in

Issues: E13-1. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Let many people use one Medici: sign-up, sign-in, sign-out, and keeping each person's data apart.

## Rules for this area

- Passwords are stored only as slow, salted hashes from a vetted library; never logged.
- Every store query is scoped to the signed-in person. A test proves one person cannot reach another's data.
- Opt-outs and suppression still apply across every account.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use `fixtures/` and fakes; never the live web, a real model or a real payment in tests.
