-- 0001 baseline: every table the app had on 2026-12-23, as each area's own code creates it.
-- Partner file: 0001_baseline.postgres.sql builds the same tables and columns.

-- Contacts and opt-outs (src/medici/store/db.py).

CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id TEXT NOT NULL,
    name TEXT NOT NULL,
    company TEXT NOT NULL,
    role_text TEXT NOT NULL,
    source_url TEXT NOT NULL,
    excerpt TEXT NOT NULL,
    saved INTEGER NOT NULL DEFAULT 0 CHECK (saved IN (0, 1)),
    contact_point_hmacs TEXT NOT NULL,
    last_verified_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS suppressions (
    identifier_hmac TEXT PRIMARY KEY NOT NULL,
    created_at TEXT NOT NULL
);

-- Listings and what hangs off them (src/medici/listings/schema.py).

CREATE TABLE IF NOT EXISTS listings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key_hash TEXT NOT NULL UNIQUE,
    source TEXT NOT NULL CHECK (source IN ('simplify', 'canadian', 'boards', 'pasted')),
    company TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    locations TEXT NOT NULL,
    posted_at TEXT,
    company_domain TEXT,
    description TEXT,
    added_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

-- Nothing but a hash, so an expired posting is recognised without keeping it.
CREATE TABLE IF NOT EXISTS removed_listings (
    key_hash TEXT PRIMARY KEY NOT NULL
);

CREATE TABLE IF NOT EXISTS listing_people (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_id INTEGER NOT NULL REFERENCES listings (id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    role_text TEXT NOT NULL,
    label TEXT NOT NULL CHECK (label IN ('recruiter', 'team')),
    confidence TEXT NOT NULL CHECK (confidence IN ('high', 'medium', 'low')),
    source_url TEXT NOT NULL,
    excerpt TEXT NOT NULL,
    company_confirmed INTEGER NOT NULL CHECK (company_confirmed IN (0, 1)),
    email TEXT,
    email_alternate TEXT,
    email_sources TEXT NOT NULL,
    no_guess_reason TEXT,
    guess_status TEXT NOT NULL CHECK (guess_status IN ('unconfirmed', 'confirmed', 'wrong'))
);
CREATE INDEX IF NOT EXISTS listing_people_by_listing ON listing_people (listing_id);

-- Outlives the person's row, which new research replaces. The name is for forget_person.
CREATE TABLE IF NOT EXISTS listing_wrong_emails (
    listing_id INTEGER NOT NULL REFERENCES listings (id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    person_name TEXT NOT NULL,
    PRIMARY KEY (listing_id, email)
);

CREATE TABLE IF NOT EXISTS listing_drafts (
    listing_id INTEGER NOT NULL REFERENCES listings (id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('email', 'resume')),
    content TEXT NOT NULL,
    PRIMARY KEY (listing_id, kind)
);

CREATE TABLE IF NOT EXISTS user_facts (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    content TEXT NOT NULL
);

-- Last successful refresh (src/medici/refresh/run.py).

CREATE TABLE IF NOT EXISTS refresh_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    last_success TEXT NOT NULL
);

-- When each job board was last read (src/medici/sources/boards/schedule.py).

CREATE TABLE IF NOT EXISTS board_reads (
    board TEXT NOT NULL,
    slug TEXT NOT NULL,
    read_at TEXT NOT NULL,
    PRIMARY KEY (board, slug)
);
