-- 0002 (Postgres): saved contacts whose source page has gone, waiting to be re-checked or
-- dropped (src/medici/network/verify.py). Partner file: 0002_saved_contact_checks.sqlite.sql.

CREATE TABLE IF NOT EXISTS saved_contact_checks (
    contact_id BIGINT PRIMARY KEY REFERENCES contacts(id) ON DELETE CASCADE,
    stale_since TEXT NOT NULL
);
