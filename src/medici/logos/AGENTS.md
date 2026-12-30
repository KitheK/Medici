# Company logos

Issues: E15-3, E15-8, E15-11, E15-12. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Find a company's logo on its own site and hand it to the web app. How and why: `docs/frontend-plan.md`, "Logos".

## Produce

- `domains.py`: which web address may stand for a company. Asks nobody.
- `source.py`: reads the home page and an icon. `images.py`: what counts as an image.
- `folder.py`: the files: one image for each address, one note for each company.
- `worker.py`: hands out what is kept at once, and fetches missing ones in one background thread.

## Rules for this area

- Ask the company's own site only: no logo service, no search engine, no other host that a page names.
- A wrong logo is worse than letters. A guessed address, or one not named after the company, counts only when its home
  page names the same company (`same_company`). Never loosen that to get more logos.
- Add a company to `KNOWN` only when its address is certain and cannot be guessed.
- Add a hiring site to `HIRING_SITES` when one shows up. A missing one is still caught by the check above.
- The shared fetch rules hold: robots.txt, public addresses, at most 1 request a second for each host. A redirect is
  followed within the site only.
- Serve only PNG, JPEG, WebP or ICO under a size limit, judged by content. Refuse SVG: it can hold scripts.
- Any failure means "no logo". It never raises to the page and never delays the list.
- `/api/logo?domain=` never has anything fetched.
- Keep files on this computer, outside the repository and the database, until the user deletes everything. Never log a
  company's name or address.
- The demo's companies are invented, so it asks nobody.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fakes; never the live web, a real model or a real key in tests.
