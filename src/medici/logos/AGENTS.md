# Company logos

Issues: E15-3. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Find a company's logo and hand it to the web app.

## Rules for this area

- Send the company's name and nothing else. Never a person, a role or the user's profile.
- Serve only PNG, JPEG or WebP under a size limit, judged by content. Refuse SVG: it can hold scripts.
- Any failure means "no logo". It never raises to the page and never delays the list.
- The shared fetch rules hold: one fixed host, its robots.txt, at most 1 request a second, and no
  redirect to another host.
- Keep nothing on disk. Never log a company's name or the key.
- Write Logo.dev's terms on credit and storage here before using it.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fakes; never the live web, a real model or a real key in tests.
