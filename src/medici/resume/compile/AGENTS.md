# Sandboxed compile

Issues: E5-4, E5-7. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Turn `.tex` into a one-page PDF safely.

## Produce

- `compiler.py`: `compile_pdf(tex, *, timeout_s=30.0) -> bytes`. Runs `pdflatex` with shell escape and
  package downloads off; raises `CompileError` on any failure.
- `sandbox.py`: run one program with a time limit and a disk limit, and kill everything it started.

## Rules for this area

- No network, no shell escape, hard timeout.
- 20 test inputs each produce a one-page PDF; overflow raises, it does not silently shrink.
- Error messages are fixed sentences. Never include TeX output, the source or a file path.
- This is not an operating-system sandbox: see the docstring in `compiler.py` for what is and is not
  enforced. Only pass it text from `resume/render`, which escapes every user value.

## Neighbours

- Uses: resume/render
- Used by: api

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use `fixtures/` and the fake model client; never the live web or a real model in tests.
