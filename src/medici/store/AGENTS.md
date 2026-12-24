# Storage, expiry and suppression

Issues: E2-5, E3-5, E8-1, E14-7, E14-8, E15-4. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Persist contacts with retention built in. SQLite first, Postgres at E8-1.

## Produce

- `db.py`: connection and schema creation.
- `identity.py`: who a person is (`PersonKey`), the one clean-up for names, companies, emails and
  URLs, and their HMACs. `optout` imports it from here; `store` never imports `optout`.
- `contacts.py`: save and read contacts, each with an `owner_id`, a `company` and `expires_at`
  (30 days when unsaved, 180 days after `last_verified_at` when saved). Reads need an `owner_id`.
- `expiry.py`: job that deletes expired rows.
- `suppression.py`: opt-out table storing an HMAC of the identifier, plus `is_suppressed()`.
- `secret_source.py`: `read_secret(NAME)` reads `NAME` or the file `NAME_FILE` names (a host's
  secret store); no default, and errors never show the value. Use it for every new secret.
- `migrate.py`: applies `migrations/NNNN_name.(sqlite|postgres).sql` in order and records them in
  `schema_migrations`.
- `postgres.py`: `connect()` opens Postgres from the `MEDICI_DATABASE_URL` secret, and refuses a
  server off this computer without `sslmode=verify-full`. The driver is the optional extra
  `medici[postgres]`; nothing else in the app may need it.
- E8-1: Postgres migrations in `migrations/`, and an encrypted, verified connection. The vault and
  encryption at rest belong to E13-2 (hosting). See `docs/security-review.md`.

## Rules for this area

- Suppression stores only an HMAC (key from the environment, at least 32 bytes; no default).
  Never the raw name or email. Hash people through `identity.py`, not `identifier_hmac` directly.
- Expiry is code, tested with a fake clock.
- No contact row without an `expires_at`.
- Every `save_contact` call must pass an `identifier`: the person's own email, profile URL or name,
  never a page that lists several people. Name plus company is always checked too.
- Rows from the first contacts table belong to `db.LEGACY_OWNER_ID` with company `""` (unknown).
- A new or changed table needs a new numbered migration for both databases, in the same PR.

## Neighbours

- Used by: scoring, optout, network, api

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use `fixtures/` and the fake model client; never the live web or a real model in tests.
