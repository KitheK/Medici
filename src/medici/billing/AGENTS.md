# Billing

Issues: E13-3. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Charge for Medici through a payment provider's hosted checkout.

## Rules for this area

- Medici never sees, stores or logs card numbers; the provider holds them.
- Plan limits are enforced in code.
- Tests use the provider's test mode or a fake, never a live charge.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use `fixtures/` and fakes; never the live web, a real model or a real payment in tests.
