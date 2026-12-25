# LaTeX renderer

Issues: E5-3, E5-6, E15-5, E5-7. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Fill Jake's resume template from validated JSON.

## Produce

- `render.py`: JSON to `.tex` using the macros in `templates/jakes.tex`.
- `escape.py`: escape & % $ # _ { } ~ ^ \ in every field.
- `templates/jakes.tex`: the template.

## Rules for this area

- Escape every user-supplied string. Tested with hostile input.
- Only an address that fully matches the short list of safe characters in `render.py` goes in `\href`
  (https or a plain email). Any other is escaped text. Never widen the list to a character that means
  something to LaTeX.
- Skills are one flat list in the JSON. The user's groups (`UserFacts.tool_groups`) are given when
  the PDF is made; a skill in no group prints under "Other", and with no groups there is one line.
- No raw `\input`, `\write18` or other commands can come from data.

## Neighbours

- Uses: resume/schema
- Used by: resume/compile

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use `fixtures/` and the fake model client; never the live web or a real model in tests.
