# Security review (E8-1)

Reviewed 2026-12-23 against `setup/phase-0` at 9cbbc1a, and brought up to date on 2026-12-24 for
the `saved_contact_checks` table (E6-2) and the profile, keys and logos (E15), and on 2026-12-26 for the
choice of AI services and the local MCP server (E17, E18). This covers how Medici stores personal data and secrets,
the checks that hold it to that, and the move to Postgres: what is built, and what waits for
hosting. Each check names its test. `tests/security/test_review_doc.py` fails if a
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
| `user_facts` | the user's own resume facts | — | until the user changes or deletes them |
| `user_profile` | the same facts as typed, and preferences (places, words, how emails end, theme) | — | until the user changes or deletes them |
| `saved_contact_checks` | none (a contact id and a time) | deleted with its contact | as its contact |
| `refresh_state`, `board_reads` | none | — | — |

## What is kept outside the database

- **Keys.** One file for each in the account's settings folder, encrypted with DPAPI on Windows and
  readable only by its owner elsewhere (`src/medici/settings/keystore.py`). No answer ever holds a key
  (`tests/api/test_keys.py`).
- **Company logos.** Image files, and a note of each company's web address, in the account's own folder, named by
  hash (`src/medici/logos/folder.py`). An SVG that could do more than be seen is refused, and logos are served under a
  policy that lets nothing in them run or load (`IMAGE_CSP` in `src/medici/api/app.py`). They say which companies have open roles, and nothing about a person.
- **The download** (E15-8) is a plain file wherever the browser puts it. It holds the user's facts and
  the details of saved people, never a key. The page tells the user to keep it private.
- **A pasted resume** (E15-9) is kept nowhere. It leaves the computer only after its contact details are
  taken out and the user has seen the result. Cleaning is by pattern and can miss an unusual detail.
- **The choice of AI services** is in `providers.json` beside the keys. It holds names of services and no key.
- **The comparison** (`python -m medici.compare`) writes one page that names real people to the user's home
  folder. A folder inside a repository is refused, and the counts file holds no names: why writing was refused
  is given in fixed words. Both files are saved as the run goes, marked unfinished, and a partial page follows
  the same opt-out rules. It reads a JSON list of postings and never runs a script.
- **The demo** has a database in memory and a key store that keeps nothing. It never reads, changes or
  tests a real key, and never opens the logos folder (`tests/api/test_demo.py`).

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

- No `execute` call in `src/medici` builds its SQL from `+`, `%`, `.format()`, `.join()`,
  `.replace()`, or an f-string that puts in anything but fixed text. Values go in only as bound
  parameters. An f-string may put in a name whose every assignment in that file is a string
  literal, such as `CHECKS_TABLE` in `network/verify.py`. Any other binding of that name (a loop,
  a parameter, `:=`, `except ... as`, an import, a `def`, a `match` capture) disqualifies it. The check looks at the call itself: SQL
  built into a variable first would get past it, so reviewers still look for that.
  - `tests/security/test_repo_hygiene.py::test_sql_is_never_built_from_text`
  - `tests/security/test_repo_hygiene.py::test_the_check_catches_built_sql`
  - `tests/security/test_repo_hygiene.py::test_fixed_text_may_name_a_table`
  - `tests/security/test_repo_hygiene.py::test_every_other_way_of_rebinding_a_name_unfixes_it`

AI services and the local MCP server:

- A key goes only to its own service, in a header over HTTPS. It is in no answer, error, log or tool result.
  - `tests/mcp/test_mcp_command.py::test_no_key_name_or_address_is_ever_written_out`
  - `tests/compare/test_compare_command.py::test_names_are_only_in_the_private_file_and_no_key_is_anywhere`
- Nothing leaves for Gemini until the user has accepted the note on its free tier, and Medici never falls back
  to another service.
- The MCP server talks to the app that started it and opens no port. That app runs as the user and is as trusted
  as the user makes it: it sees what the tools return, and its provider does too.
  - `tests/mcp/test_mcp_command.py::test_it_opens_no_port`
- The model behind that app is not trusted. It may be steered by a posting, so a tool that replaces or deletes
  asks the user through the app. A yes counts once, for ten minutes, and only for what was asked.
  - `tests/mcp/test_mcp_server.py::test_nothing_is_deleted_without_a_yes`
  - `tests/mcp/test_mcp_server.py::test_a_yes_counts_only_for_what_was_asked`
  - `tests/mcp/test_mcp_server.py::test_a_signed_yes_cannot_be_changed_moved_kept_or_used_twice`
  - `tests/mcp/test_mcp_server.py::test_an_app_that_cannot_ask_changes_nothing_and_the_model_never_sees_the_question`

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

- `0001_baseline` builds every table the app had on 2026-12-23, and `0002_saved_contact_checks`
  adds E6-2's table, each in SQLite and in Postgres. On an empty SQLite
  database the result matches, column for column, what each area's own start-up code builds, and
  the app runs on it. Migrations are forward-only and numbered without gaps. Each one runs in one
  transaction and is recorded in `schema_migrations`. They hold schema only: no rows, addresses
  or secrets. A missing or empty `migrations/` folder (an install that is not a checkout or an
  editable install) is an error, never "nothing to do".
  - `tests/security/test_schema_migrations.py::test_migrations_run_on_an_empty_database`
  - `tests/security/test_schema_migrations.py::test_migrations_build_every_table_the_app_builds`
  - `tests/security/test_schema_migrations.py::test_running_again_changes_nothing`
  - `tests/security/test_schema_migrations.py::test_the_app_can_use_a_migrated_database`
  - `tests/security/test_schema_migrations.py::test_a_failing_migration_leaves_nothing_behind`
  - `tests/security/test_schema_migrations.py::test_versions_are_numbered_without_gaps`
  - `tests/security/test_schema_migrations.py::test_every_migration_has_a_partner_for_each_database`
  - `tests/security/test_schema_migrations.py::test_a_stray_file_in_migrations_is_refused`
  - `tests/security/test_schema_migrations.py::test_a_missing_or_empty_migrations_folder_is_an_error`
  - `tests/security/test_schema_migrations.py::test_migrations_hold_no_data_or_secrets`
- The Postgres files define the same tables and columns as their SQLite partners and use no
  SQLite-only syntax. The runner uses them, with `%s` placeholders, on a Postgres connection.
  - `tests/security/test_schema_migrations.py::test_postgres_files_define_the_same_tables_and_columns`
  - `tests/security/test_schema_migrations.py::test_postgres_files_use_no_sqlite_only_syntax`
  - `tests/security/test_schema_migrations.py::test_postgres_runner_uses_its_own_files_and_placeholders`
- On a real Postgres 16 server, in a schema of its own, the migrations run, a second run changes
  nothing, the columns match the SQLite build, identity ids are filled in, and the foreign keys
  and cascades hold. CI's integration job starts a throwaway `postgres:16` service and sets
  `MEDICI_REQUIRE_POSTGRES=1`, so there these tests fail, never skip, if the service or driver is
  missing. On a computer with neither, they are skipped.
  - `tests/security/test_postgres_migrations.py::test_postgres_migrations_run_on_an_empty_database`
  - `tests/security/test_postgres_migrations.py::test_postgres_keys_and_cascades_work`

Connections to Postgres (`src/medici/store/postgres.py`):

- The address is a secret, read from `MEDICI_DATABASE_URL` or `MEDICI_DATABASE_URL_FILE`, with no
  default. A server that is not on this computer must be reached with `sslmode=verify-full`,
  which means an encrypted connection and a certificate checked against the host name.
  `require`, `verify-ca`, a later `sslmode` that weakens an earlier one, an extra remote host,
  `host=` or `hostaddr=` pointing elsewhere and an empty host (which would fall back to `PGHOST`)
  are refused without it, and `service=` always, before anything is opened. Errors never show the address: when a connection fails, the
  driver's own message is dropped and only the kind of error is named. The driver,
  psycopg 3, is the optional extra `medici[postgres]`: the local app needs only pypdf, which reads an uploaded PDF
  in a process of its own.
  - `tests/security/test_postgres_connection.py::test_local_or_verified_addresses_are_accepted`
  - `tests/security/test_postgres_connection.py::test_a_remote_server_needs_verify_full`
  - `tests/security/test_postgres_connection.py::test_a_service_entry_is_refused`
  - `tests/security/test_postgres_connection.py::test_only_postgres_addresses_are_accepted`
  - `tests/security/test_postgres_connection.py::test_errors_never_show_the_address_or_its_password`
  - `tests/security/test_postgres_connection.py::test_a_failed_connection_does_not_show_what_the_driver_said`
  - `tests/security/test_postgres_connection.py::test_an_insecure_address_is_never_opened`
  - `tests/security/test_postgres_connection.py::test_the_address_comes_from_the_secret`
  - `tests/security/test_postgres_connection.py::test_there_is_no_default_address`
  - `tests/security/test_postgres_connection.py::test_a_missing_driver_says_how_to_install_it`

Existing checks this review relies on, outside `tests/security/`: log masking
(`tests/privacy/test_log_hygiene.py`), prompt-injection handling (`tests/privacy/test_injection.py`),
no real contacts in fixtures (`tests/privacy/test_no_real_contacts.py`), owner separation
(`tests/store/test_ownership.py`), expiry with a fake clock (`tests/store/test_expiry*.py`).

## Findings

1. **The database file is not encrypted.** Python's built-in `sqlite3` has no encryption, and
   SQLCipher would be a new dependency. On one person's computer this rests on disk encryption
   (BitLocker or FileVault). Once hosted, the managed Postgres's encryption at rest covers it
   (choice 4).
2. **Email guesses are stored in clear** in `listing_people` and `listing_wrong_emails`, unlike
   saved contacts. They have to be, because they are shown to the user. They last 14 days, and an
   opt-out removes them. Column encryption would need a new dependency; choice 4 is not to add it
   for now.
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
   Postgres means porting them as well. The migrations and the connection above are the schema
   and connection half. Porting the callers is E14-7.

7. **A connected AI app is outside Medici's control.** Medici cannot make it show a question honestly, or stop it
   answering one by itself. What it has seen stays with it and its provider, also after an opt-out. The setup guide
   (`docs/mcp.md`) says to connect only an app the user trusts.
8. **The web app and the MCP server are two programs.** Each keeps its own limit of one request a second for a
   site, so together they can reach two. Inside one program the pages that a refresh, the search for people and
   the logos read count together; the feeds of the job boards, on other hosts, count apart (`PROGRAM` in `src/medici/fetch/ratelimit.py`).

## The Postgres move: working choices

The owner asked for these five to be used as working choices, to confirm when reviewing the PR:

1. **Driver.** psycopg 3, as the optional extra `medici[postgres]` (`make install-postgres`). The
   local app needs only pypdf.
2. **Postgres in CI.** A `postgres:16` service in the integration job, which runs
   `tests/security/test_postgres_migrations.py` against it. Its password is a throwaway for that
   service only.
3. **Secrets.** They come from the host's own secret store, as variables or `*_FILE` mounts, read
   by `read_secret`. No vault SDK.
4. **Encryption.** In transit, `sslmode=verify-full` to any server off this computer, enforced by
   `postgres.connect`. At rest, the managed database's own encryption. No column encryption.
5. **Porting the callers.** The nine `sqlite3` modules outside the store move in E14-7, not here.

The owner moved two requirements to hosting (E13-2) on 2026-12-24: keeping every secret in a vault,
and encrypting the database at rest. E13-2 also sets `MEDICI_DATABASE_URL`. The launch check (E8-3)
depends on E13-2, so all of it comes before launch. Until E14-7 the
running app still uses SQLite; `postgres.connect` and the Postgres migrations are ready for it.

## What this unblocks

- **E13-1 (accounts).** `owner_id` is already on every contact, and the migrations give a place
  to add a `users` table: write `0003_accounts.*.sql`. Password hashing can use the standard
  library's `hashlib.scrypt`.
- **E13-2 (hosting).** Secrets come from `NAME` or `NAME_FILE`, so any host's secret store works.
  The database address is the secret `MEDICI_DATABASE_URL`, with `sslmode=verify-full`. A fresh
  database is built by `migrate.apply(postgres.connect(), dialect="postgres")`.
- **E13-4 (backups).** The retention rules above (14, 30 and 180 days) and HMAC-only opt-outs are
  what a backup has to respect. The suppressions table is what lets an opt-out reach a restored
  backup: replay it after a restore.
