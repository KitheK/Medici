# Migrations

Issue: E8-1, E15-5. Database migrations for the move from SQLite to Postgres. Each migration is forward-only, named with a sequence number, and has a test that runs it on an empty database. Never put real data or secrets in a migration.

## Layout

- Each migration is a pair: `NNNN_name.sqlite.sql` and `NNNN_name.postgres.sql`, numbered from
  `0001` with no gaps. Both files build the same tables and columns.
- `src/medici/store/migrate.py` runs them, each in one transaction, and records each one in
  `schema_migrations`. Any other `.sql` file here is refused.
- Plain DDL only: no rows, no `$$` function bodies. Postgres files use no SQLite-only syntax.
- `0001_baseline` matches what the app's own start-up code builds. A new or changed table needs a
  new migration, never an edit to an old one.
- Tests: `tests/security/test_schema_migrations.py`, plus
  `tests/security/test_postgres_migrations.py` on a real Postgres (CI's integration job; skipped
  on a computer without the driver and `MEDICI_TEST_DATABASE_URL`).
