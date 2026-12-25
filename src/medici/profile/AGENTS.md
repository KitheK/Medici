# Profile data

Issues: E15-5, E15-8, E15-9, E5-9, E16-3. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

The user's own profile: facts, preferences, what is missing, the download and deletion.

## Reading an uploaded resume

`read_file.py` tells what a file is from its bytes and hands it to `read_word.py`, `read_latex.py` or
`read_pdf.py`. `pdf_process.py` runs alone in a process of its own and may import only the standard
library and pypdf.

- An uploaded file is hostile input. Limit sizes while reading, and add nothing that can go back over
  what it read. Never run or open anything a file names.
- The file and its text are never written to disk, logged or put in an error.

## Rules for this area

- Name, email, phone, city, links and preferences never reach a model.
- Facts saved by an older version always load.
- Deleting everything keeps opt-outs and their key. The download never holds a key.
- Never ask for a sensitive detail such as age, gender or a work permit.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fakes; never the live web, a real model or a real key in tests.
