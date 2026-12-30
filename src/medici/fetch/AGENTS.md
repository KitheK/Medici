# Fetch wrapper

Issues: E2-3, E3-6, E14-5, E15-12. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

The only code path allowed to touch the network for page content. Everything else calls this.

## Produce

- `fetcher.py`: `Fetcher.get(url) -> Page | Skipped` returning Markdown text, final URL and fetch time.
- `robots.py`: robots.txt check using the standard-library parser, cached per host.
- `allowlist.py`: host allowlist; anything else raises `NotAllowed`. `company_host` refuses names
  that cannot be a company's site (IP addresses, local names, LinkedIn).
- `company.py`: `company_fetcher(domain)`, the one way to build a fetcher for a company's site.
- `connect.py`: looks a name up once, refuses it unless every address is public, and connects to
  the address it checked. Only http and https, and no proxies.
- `ratelimit.py`: 1 request per second per site, counted together for the whole program.
- `html.py`: HTML to Markdown conversion, dropping scripts, styles and hidden elements.

## Rules for this area

- Obey robots.txt. A disallowed path is skipped, not retried.
- Reject off-allowlist URLs before any request is made.
- At most 1 request per second per host, enforced in code and tested with a fake clock.
- Identify honestly with a descriptive User-Agent. No login pages, no LinkedIn, no CAPTCHA bypass.
- Never open a posting's address with plain `urllib`: it follows proxies, `ftp:` and `file:`, and
  checks no address. No setting or environment variable turns the address check off.
- Tests use the local fixture site (`fixtures/serve.py`), never the live web.

## Neighbours

- Uses: fixtures (tests only)
- Used by: contacts, crawl, email, network

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use `fixtures/` and the fake model client; never the live web or a real model in tests.
