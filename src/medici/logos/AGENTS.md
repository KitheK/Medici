# Company logos

Issues: E15-3, E15-8, E15-11. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Find a company's logo and hand it to the web app.

## Produce

- `worker.py`: hands out the logos kept here at once, and fetches missing ones in one background thread.
- `source.py`: the three requests to Logo.dev. `folder.py`: the files. `images.py`: what counts as an image.

## Rules for this area

- Send the company's name and nothing else. Never a person, a role or the user's profile.
- Serve only PNG, JPEG or WebP under a size limit, judged by content. Refuse SVG: it can hold scripts.
- Any failure means "no logo". It never raises to the page and never delays the list.
- The shared fetch rules hold: fixed Logo.dev hosts, robots.txt, at most 1 request a second for
  each host, and no redirect to another host.
- Ask the API at `api.logo.dev` with the secret key, in a header. Its answer holds a signed download
  address under `img.logo.dev/assets/`: fetch that once, without the key ("send no key with it"), and
  keep the file. Allow only these two hosts.
- Search first and compare names: the logo answer does not name the company, and "the top match can be
  the wrong company". A wrong logo is worse than letters. A search costs next to nothing; a logo costs
  2 of the free plan's 500 monthly credits.
- A `202` means the logo is being prepared: ask once more after a minute. A `401` or `403` means the key
  is refused: ask nothing until it changes.
- Never fetch an ordinary image address (`img.logo.dev/NAME?token=...`): a server that passes those
  images on breaks Logo.dev's fair use rules ("Load Logo.dev CDN images in your users' browsers and
  apps. Don't fetch them from a script or a crawler").
- Keep the image file on this computer, outside the repository and the database, and delete it once
  no live listing has that company. Never log a company's name or the key.
- The demo's companies are invented, so it asks nobody.
- Show the credit link wherever a logo is shown. The terms are summed up in `docs/frontend-plan.md`, as
  read on 2026-12-24. Read the live pages again before changing how the API is used.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fakes; never the live web, a real model or a real key in tests.
