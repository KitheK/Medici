# Editable resume

Issues: E12-2, E5-6, E15-5, E5-7. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Let the user change the resume and see what is not in their facts.

## Produce

- `edit.py`: `document_from_edits` (raises `ValueError` for a wrong shape) and `edited_pdf` (raises
  `CompileError`, or `PageLimitError` when over one page).
- `check.py`: `check_edits`, a list of warnings.
- `text.py`: cleaning and places, shared by both.

## Rules for this area

- The user's own edits are allowed with a warning. Model output still has to pass the strict validator.

- A warning is `<place>: <what is wrong>.` The place ends at the first `: ` and is one of
  `Education N, field`, `Experience N, field`, `Project N, field` or `Skill N`, counted from 1, where
  field is `school`, `degree`, `dates`, `location`, `employer`, `title`, `name`, `bullet M` or `tool M`.
- Keep text exactly as typed when saving. Only `edited_pdf` tidies spaces and leaves out blank lines.
- Errors give the place, never the text. Warnings do quote the text, so never log them.
- Escape everything that reaches LaTeX with `escape_latex`.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fake clients; never the live web or a real model in tests.
