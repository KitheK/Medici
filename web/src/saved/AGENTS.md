# web/src/saved: the saved list

Issues: E14-2, E16-3. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md` and `web/AGENTS.md`.

## Produce here
- The screen listing the people the user saved, with export, delete one and delete all.

## Rules
- A person is saved only when the user clicks Save. Nothing is saved on its own.
- Show each person's source link, exact excerpt and when they were last checked; mark stale ones.
- Deleting asks once, says it cannot be undone, and then deletes at once.
- No send button.
