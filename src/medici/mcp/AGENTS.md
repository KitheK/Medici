# Local MCP server

Issues: E18-2. Read the issue's `acceptance` list in `issue_map.json` and `docs/providers-plan.md`.

## Purpose

Offer `medici.tools` to an AI app on this computer over standard input and output.

## Rules for this area

- No port, no HTTP. Only protocol messages on standard output; standard error holds counts and tool names.
- Ask through elicitation when the app can. When it cannot, change nothing and say where to do it.
- Never answer with a key, and never accept one.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fakes; never a real key, model or the live web.
