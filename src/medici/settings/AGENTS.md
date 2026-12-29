# Key store

Issues: E15-4, E15-8, E17-1, E15-11. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Keep the user's own keys on this computer and give them to the code that needs them.

## Rules for this area

- No answer, log line, error or repr may hold any part of a key.
- Windows: encrypt with DPAPI for the account. Elsewhere: a file only its owner can read. Never the
  database, never the repository, never the download.
- A key set in the terminal wins.
- The opt-out key is created once and never shown, replaced or removed.
- Local use only. Hosted accounts are E13-1.

## Produce

- `keystore.py`: one file for each key, in the account's own settings folder (`MEDICI_KEYS_DIR` changes
  it). `dpapi.py`: Windows' encryption for the account.
- `keys.py`: the state of each key, and save, create, delete and test. Code that needs a key calls
  `current()`; the opt-out key is read through `store/suppression.py`.
- `choice.py`: which provider writes and which one searches, in `providers.json` beside the keys. No key in it.

## Known limits

- An opt-out key in the terminal that differs from the stored one wins, and opt-outs made with the
  other key are then not recognised. Use one or the other, never both.
- Losing the settings folder loses the opt-out key. It has to be backed up with the account's files.
- Any program running as the same user can read the keys. DPAPI and file permissions keep out other
  accounts, not other programs.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fakes; never the live web, a real model or a real key in tests.
