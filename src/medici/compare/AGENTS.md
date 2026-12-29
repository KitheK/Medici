# Compare providers

Issues: E17-5, E17-7. Read the issue's `acceptance` list in `issue_map.json` and `docs/providers-plan.md`.

## Purpose

Run the same postings through each provider and show counts side by side.

## Rules for this area

- Counts only on the screen and in the shareable file. Names go to one private file, outside the repository.
- Stop at the cost cap. A rehearsal costs nothing.
- Postings come from a JSON list. Never run a script to find them.
- `reasons.py` turns a refusal into fixed words. New wording in a check needs a kind there (tested).
- Save after each posting and each piece of writing, marked unfinished until the end.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fakes; never a real key, model or the live web.
