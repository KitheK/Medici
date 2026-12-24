"""Tables for listings and everything linked to them."""

LISTINGS_DDL = """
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

-- Preferences, and one number that every save of the profile raises, facts included.
CREATE TABLE IF NOT EXISTS user_profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    version INTEGER NOT NULL,
    preferences TEXT NOT NULL
);
"""
