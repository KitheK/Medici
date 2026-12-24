# Company logos

Issues: E15-3. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Find a company's logo and hand it to the web app.

## Rules for this area

- Send the company's name and nothing else. Never a person, a role or the user's profile.
- Serve only PNG, JPEG or WebP under a size limit, judged by content. Refuse SVG: it can hold scripts.
- Any failure means "no logo". It never raises to the page and never delays the list.
- The shared fetch rules hold: fixed Logo.dev hosts, robots.txt, at most 1 request a second for
  each host, and no redirect to another host.
- Ask the API at `api.logo.dev` with the secret key, in a header. Its answer holds a signed download
  address, reported to be under `img.logo.dev/assets/`: fetch that once, without the key, and keep the
  file. Allow only these two hosts.
- Never fetch an ordinary image address (`img.logo.dev/NAME?token=...`): a server that passes those
  images on breaks Logo.dev's fair use rules.
- Keep the image file on this computer, outside the repository and the database, and delete it once
  no live listing has that company. Never log a company's name or the key.
- Show the credit link wherever a logo is shown. The terms are summed up in `docs/frontend-plan.md`;
  read the live pages before using the API, and correct both files if they differ.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fakes; never the live web, a real model or a real key in tests.
