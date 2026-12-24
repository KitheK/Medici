-- 0003 (Postgres): the user's preferences, and the number every save of the profile raises
-- (src/medici/listings/schema.py). Partner file: 0003_user_profile.sqlite.sql.

CREATE TABLE IF NOT EXISTS user_profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    version INTEGER NOT NULL,
    preferences TEXT NOT NULL
);
