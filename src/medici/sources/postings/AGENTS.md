# A posting's own page

Issues: E10-5, E15-12, E3-7. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Fill in the description of a listing that came without one, from the page it links to.

## Produce

- `page.py`: the description a page publishes for programs. Asks nobody.
- `read.py`: opens each page, politely, and remembers which ones had nothing.

## Rules for this area

- Open the listing's own link and nothing else. Never LinkedIn, never a page that a posting's text names.
- robots.txt, public addresses, https only, and a size limit. A redirect is followed on the same host only.
- One request a second for each site. All customers of one hiring service (`*.myworkdayjobs.com`) are one site.
- A site that says it is busy is left alone for a minute, or as long as it asks; after the third time, until the next refresh. No login, no way around a block.
- A blank description, unlike NULL, named someone who asked to be left out. Never read or fill it again.
- The text is untrusted, like every posting's.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fakes; never the live web.
