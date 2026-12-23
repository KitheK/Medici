# Security review (E8-1)

Reviewed 2026-12-23 against `setup/phase-0` at 9cbbc1a. This covers how Medici stores personal
data and secrets today, the checks that hold it to that, and what still has to be decided before
the move to Postgres. Each check names its test. `tests/security/test_review_doc.py` fails if a
named test is missing, or if a test in `tests/security/` is not named here.

## How Medici runs today

Medici is a single-user program on one computer. The web page and JSON API are served on
`127.0.0.1` only, and requests with any other `Host` header are refused. All data is in one
SQLite file (`MEDICI_DB`, by default `data/medici.db`), which is git-ignored. There are no
accounts. `owner_id` keeps saved contacts apart in code, but nothing signs anyone in yet (E13-1).

## What the database holds

| Table | Personal data | How it is protected | How long |
|---|---|---|---|
| `contacts` | name, company, role, source URL, excerpt | email and profile URL kept only as HMACs (`contact_point_hmacs`) | 30 days unsaved, 180 days after last check when saved |
| `suppressions` | none in clear | HMAC-SHA256 of each identifier; key from the environment, 32+ bytes, no default | kept, so an opt-out lasts |
| `listings`, `removed_listings` | none about people (postings, and hashes of removed ones) | — | 14 days |
| `listing_people` | name, role, excerpt, **email guess in clear** | deleted with its listing; opt-out removes it | 14 days (with the listing) |
| `listing_wrong_emails` | **email and name in clear** | deleted with its listing; opt-out removes it | 14 days |
| `listing_drafts` | drafted email and resume text | deleted with its listing | 14 days |
| `user_facts` | the user's own resume facts | — | until the user changes them |
| `refresh_state`, `board_reads` | none | — | — |

## Checks in force

Secrets:

- A secret is read from `NAME`, or from the file `NAME_FILE` names. That is how Docker,
  Kubernetes and systemd credentials, and most hosts' secret stores, hand a secret to a program.
  There is no default, and errors name the variable but never the value
  (`src/medici/store/secret_source.py`).
  - `tests/security/test_secret_source.py::test_reads_the_value_from_the_environment`
  - `tests/security/test_secret_source.py::test_reads_the_value_from_a_mounted_file`
  - `tests/security/test_secret_source.py::test_a_missing_secret_has_no_default`
  - `tests/security/test_secret_source.py::test_a_blank_secret_counts_as_missing`
  - `tests/security/test_secret_source.py::test_both_sources_at_once_is_refused`
  - `tests/security/test_secret_source.py::test_an_unreadable_file_names_the_variable_but_not_the_value`
  - `tests/security/test_secret_source.py::test_a_short_secret_is_refused_without_echoing_it`
- The suppression key uses this reader, so `MEDICI_SUPPRESSION_KEY_FILE` works. It still needs
  32 bytes and still has no default.
  - `tests/security/test_secret_source.py::test_the_suppression_key_can_come_from_a_mounted_file`
  - `tests/security/test_secret_source.py::test_the_suppression_key_still_has_no_default`
  - `tests/security/test_secret_source.py::test_a_short_suppression_key_from_a_file_is_refused`
- No tracked file holds a key, token, private key or a database URL with a password in it. No
  database or `.env` file is tracked, and `.gitignore` keeps them out.
  - `tests/security/test_repo_hygiene.py::test_no_tracked_file_holds_a_secret`
  - `tests/security/test_repo_hygiene.py::test_no_database_or_env_file_is_tracked`
  - `tests/security/test_repo_hygiene.py::test_gitignore_keeps_secrets_and_data_out`

SQL:

- No `execute` call in `src/medici` builds its SQL from an f-string, `+`, `%`, `.format()`,
  `.join()` or `.replace()`. Values go in only as bound parameters. The check looks at the call
  itself: SQL built into a variable first would get past it, so reviewers still look for that.
  - `tests/security/test_repo_hygiene.py::test_sql_is_never_built_from_text`
  - `tests/security/test_repo_hygiene.py::test_the_check_catches_built_sql`

Data on disk:

- A contact's email and profile URL never reach the database file. An opt-out is stored only as
  HMACs. With `secure_delete` on, an opted-out person's name is overwritten in the file, not just
  unlinked. Every connection turns on `secure_delete` and `foreign_keys`. The server listens only
  on this computer.
  - `tests/security/test_data_at_rest.py::test_a_contacts_email_and_profile_are_never_written_to_disk`
  - `tests/security/test_data_at_rest.py::test_opt_outs_hold_only_hmacs`
  - `tests/security/test_data_at_rest.py::test_an_opted_out_person_is_overwritten_on_disk`
  - `tests/security/test_data_at_rest.py::test_secure_delete_and_foreign_keys_are_on_for_every_connection`
  - `tests/security/test_data_at_rest.py::test_the_local_server_listens_only_on_this_computer`

Migrations (`migrations/`, run by `src/medici/store/migrate.py`):

- `0001_baseline` builds every table the app has, in SQLite and in Postgres. On an empty SQLite
  database the result matches, column for column, what each area's own start-up code builds, and
  the app runs on it. Migrations are forward-only and numbered without gaps. Each one runs in one
  transaction and is recorded in `schema_migrations`. They hold schema only: no rows, addresses
  or secrets.
  - `tests/security/test_schema_migrations.py::test_migrations_run_on_an_empty_database`
  - `tests/security/test_schema_migrations.py::test_migrations_build_every_table_the_app_builds`
  - `tests/security/test_schema_migrations.py::test_running_again_changes_nothing`
  - `tests/security/test_schema_migrations.py::test_the_app_can_use_a_migrated_database`
  - `tests/security/test_schema_migrations.py::test_a_failing_migration_leaves_nothing_behind`
  - `tests/security/test_schema_migrations.py::test_versions_are_numbered_without_gaps`
  - `tests/security/test_schema_migrations.py::test_every_migration_has_a_partner_for_each_database`
  - `tests/security/test_schema_migrations.py::test_a_stray_file_in_migrations_is_refused`
  - `tests/security/test_schema_migrations.py::test_migrations_hold_no_data_or_secrets`
- The Postgres files define the same tables and columns as their SQLite partners and use no
  SQLite-only syntax. The runner uses them, with `%s` placeholders, on a Postgres connection.
  This is checked against a stand-in connection: **no Postgres server has run them yet** (see
  open decisions).
  - `tests/security/test_schema_migrations.py::test_postgres_files_define_the_same_tables_and_columns`
  - `tests/security/test_schema_migrations.py::test_postgres_files_use_no_sqlite_only_syntax`
  - `tests/security/test_schema_migrations.py::test_postgres_runner_uses_its_own_files_and_placeholders`

Existing checks this review relies on, outside `tests/security/`: log masking
(`tests/privacy/test_log_hygiene.py`), prompt-injection handling (`tests/privacy/test_injection.py`),
no real contacts in fixtures (`tests/privacy/test_no_real_contacts.py`), owner separation
(`tests/store/test_ownership.py`), expiry with a fake clock (`tests/store/test_expiry*.py`).

## Findings

1. **The database file is not encrypted.** Python's built-in `sqlite3` has no encryption, and
   SQLCipher would be a new dependency. On one person's computer this rests on disk encryption
   (BitLocker or FileVault). Once hosted, the managed Postgres's encryption at rest covers it.
   Open: decision 4.
2. **Email guesses are stored in clear** in `listing_people` and `listing_wrong_emails`, unlike
   saved contacts. They have to be, because they are shown to the user. They last 14 days, and an
   opt-out removes them. Column encryption would need a new dependency (decision 4).
3. **Excerpts can hold an email.** `contacts.excerpt` is the quoted source text. When it holds an
   address, that address is in the file in clear. An opt-out by that address still finds and
   deletes it (`excerpt_email_digests`). Masking addresses in the excerpt before saving belongs to
   the store, and is a small follow-up.
4. **There is no sign-in.** Anyone who can reach `127.0.0.1` on this computer can use the API.
   That is acceptable for a local single-user tool, but it must change before hosting (E13-1).
5. **The database file's permissions are left to the folder it is in.** On a shared computer
   another account may be able to read `data/medici.db`. Creating it owner-only is a small
   follow-up for POSIX systems. Windows needs ACLs.
6. **Most of the code is tied to SQLite.** 13 modules take a `sqlite3.Connection` and use
   SQLite-only SQL (`?` placeholders, `INSERT OR IGNORE`, `BEGIN IMMEDIATE`, `PRAGMA`,
   `sqlite_master`, `lastrowid`). Nine of them are outside this issue's files, in seven areas:
   `listings`, `network`, `optout`, `api`, `refresh`, `research` and `sources`. Moving the running app to
   Postgres means porting them as well. The migrations above are only the schema half.

## The Postgres move: done and open

Done here, with no new dependency: the secret reader (env or mounted file), the numbered
migrations for both databases and the runner, and this review.

Open decisions (for the project owner):

1. **Driver.** Postgres needs a driver, and the project has no runtime dependencies.
   Recommended: psycopg 3 as an optional extra (`pip install medici[postgres]`), so the local app
   stays dependency-free. The other choice is pg8000, which is pure Python but slower and less
   used.
2. **Postgres in CI.** Running the Postgres migrations for real needs a `postgres` service in the
   integration job. That changes `.github/workflows/ci.yml`, which is outside this issue's files.
   Recommended: a `postgres:16` service in the integration job only, plus an integration test that
   runs `migrate.apply(..., dialect="postgres")` against it.
3. **Vault and host.** "Secrets in a vault" depends on where Medici runs (E13-2). Recommended:
   the host's own secret store, passed in as env vars or `*_FILE` mounts. That already works with
   this reader and needs no SDK. HashiCorp Vault, Doppler and 1Password would each add a service
   or a dependency.
4. **Encryption.** Recommended: TLS to the database (`sslmode=verify-full`) plus the managed
   Postgres's own encryption at rest, and no column encryption for now. Column encryption of
   `listing_people.email`, `user_facts` and drafts would need the `cryptography` package.
5. **Porting the callers.** Recommended: a new issue (say E8-2), with its own `files_allowed`, to
   move the 13 modules behind the store's connection, rather than widening E8-1.

## What this unblocks

- **E13-1 (accounts).** `owner_id` is already on every contact, and the migrations give a place
  to add a `users` table: write `0002_accounts.*.sql`. Password hashing can use the standard
  library's `hashlib.scrypt`.
- **E13-2 (hosting).** Secrets come from `NAME` or `NAME_FILE`, so any host's secret store works.
  A fresh database is built by `migrate.apply`.
- **E13-4 (backups).** The retention rules above (14, 30 and 180 days) and HMAC-only opt-outs are
  what a backup has to respect. The suppressions table is what lets an opt-out reach a restored
  backup: replay it after a restore.
