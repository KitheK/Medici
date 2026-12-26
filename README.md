<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/hero-banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/readme/hero-banner-light.svg">
  <img alt="Medici — find the people, then write to them yourself. Saved locally, privacy-first, you send every message." src="docs/assets/readme/hero-banner-light.svg" width="1200">
</picture>

# Medici

**Turn one job posting into a sourced outreach plan** — a suspected recruiter, two team members, a
labelled unverified email-format guess, and a one-page Jake's-format resume built only from your own
facts. Medici is a calm, **local-first** research workspace: it **never** emails, messages, or
connects on your behalf.

Status: Phase 0 setup. Track delivery in [`docs/build-plan.md`](docs/build-plan.md),
[`progress/`](progress/), and [`issue_map.json`](issue_map.json).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/privacy-guardrails-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/readme/privacy-guardrails-light.svg">
  <img alt="Privacy guardrails: public pages only, no LinkedIn scraping, no auto-sending, max three people per job, thirty-day expiry for unsaved results, HMAC opt-outs" src="docs/assets/readme/privacy-guardrails-light.svg" width="1200">
</picture>

## What problem it solves

Job search outreach is repetitive and easy to get wrong: too many cold emails, guessed addresses
treated as fact, resumes that invent credentials, and tools that blast inboxes for you. Medici keeps
you in control. For each open role it researches **at most three people** (one suspected recruiter
and two team members), shows **public proof** (source URL and exact excerpt), labels every address
guess **unverified**, and drafts copy you edit before **you** send it. Everything runs on your machine;
unsaved results expire after **30 days**, and listings themselves last **14 days**.

## Platform walkthrough

The web app is plain HTML, CSS, and ES modules served by Python ([`web/`](web/)): Playfair Display
for the **Medici** wordmark, Inter everywhere else, pill navigation, soft cards, emerald
**Saved locally** chip, and countdown rings driven by [`web/src/app/ring.js`](web/src/app/ring.js).
Company marks are loaded through Medici's own [`/api/listings/{id}/logo`](src/medici/api/logos.py)
route (optional [`MEDICI_LOGO_KEY`](src/medici/settings/keys.py)); screenshots below use invented
demo data and locally cached logos — not live third-party fetches.

### Open roles workspace

Live counts, newest roles, and the left-hand role rail. Each card shows the company mark, days left,
and whether the posting is new.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/screenshots/home-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/readme/screenshots/home-light.png">
  <img alt="Medici home workspace with open roles, company logos in the rail and newest-roles grid" src="docs/assets/readme/screenshots/home-light.png" width="1440">
</picture>

### Role detail: people, proof, fit, and drafts

One role opens beside the list. People carry confidence labels and quoted excerpts; email guesses
stay **unverified** when sources disagree. The right lane compares posting language to your profile
(words only — not a prediction) and holds drafts you copy out yourself.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/screenshots/listing-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/readme/screenshots/listing-light.png">
  <img alt="Role detail with Copperleaf Robotics logo, people and proof cards, skill overlap, and unverified email guess" src="docs/assets/readme/screenshots/listing-light.png" width="1440">
</picture>

### Applications tracker

Stages for roles you are pursuing — stored in this browser only until the listing expires.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/screenshots/applications-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/readme/screenshots/applications-light.png">
  <img alt="Applications tracker with company logos visible in the open-roles sidebar" src="docs/assets/readme/screenshots/applications-light.png" width="1440">
</picture>

### Profile and Jake's-format resume

Your facts live under **Profile**; Medici builds a one-page resume only from what you entered and
lets you preview the PDF locally.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/readme/screenshots/profile-light.png">
  <img alt="Profile overview with readiness for finding people, writing email, and making a resume, plus preview my resume" src="docs/assets/readme/screenshots/profile-light.png" width="1440">
</picture>

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/pipeline-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/readme/pipeline-light.svg">
  <img alt="Pipeline: job posting, find people with proof, check addresses as unverified, write drafts — Medici never sends" src="docs/assets/readme/pipeline-light.svg" width="1200">
</picture>

| Stage | What Medici does |
| --- | --- |
| **Listings** | Daily refresh of open Canadian roles ([`src/medici/refresh`](src/medici/refresh)), plus paste-a-job ([`web/src/listings/paste.js`](web/src/listings/paste.js)). |
| **People lane** | Posting parser, allowlisted fetch ([`src/medici/fetch`](src/medici/fetch)), crawl + extract ([`src/medici/crawl`](src/medici/crawl), [`src/medici/contacts`](src/medici/contacts)), score and cap at three ([`src/medici/scoring`](src/medici/scoring)). |
| **Email step** | Company-published addresses first, then public format directories — always labelled unverified ([`src/medici/email`](src/medici/email)). |
| **Resume lane** | Facts → structured document → render/compile ([`src/medici/resume`](src/medici/resume)); validator rejects anything not in your profile. |
| **Review UI** | [`src/medici/api`](src/medici/api) + [`web/`](web/): copy buttons only — no send tool anywhere. |

Runtime model for builders: **Claude Haiku 5.5** (`claude-haiku-5-5`) via [`src/medici/model`](src/medici/model). See [`docs/architecture.md`](docs/architecture.md) for the full map.

## Privacy and trust

Rules are enforced in code and tests ([`AGENTS.md`](AGENTS.md), [`tests/privacy/`](tests/privacy/)):

- Public pages only; obey **robots.txt**, allowlist, and **1 request/second per host**.
- **No LinkedIn scraping**; no logging of names or emails.
- Opt-outs live in a suppression table as **HMAC** of the identifier, never the raw value.
- Saved contacts go stale after **180 days** without re-verification.
- Strict content security policy on the web app; the browser never fetches third-party pages.
- **No send tool** — Medici never automates outreach.

## Repository layout

| Path | Purpose |
| --- | --- |
| [`src/medici/`](src/medici/) | Python core: fetch, contacts, email, resume, API, batch, agent, refresh |
| [`web/`](web/) | Review UI, profile screens, editor |
| [`tests/`](tests/) | Unit, integration, e2e, privacy (mirrors `src/medici/`) |
| [`fixtures/`](fixtures/) | Invented local site and postings for tests |
| [`tools/`](tools/) | Issue map, GitHub sync, reviewer pick |
| [`docs/`](docs/) | Architecture, build plan, setup; readme art in [`docs/assets/readme/`](docs/assets/readme/) |

## Quick start

```bash
make install   # editable install with dev tools
make ci        # lint, tests, privacy tests, issue-map validation
make next      # which issue is ready to build
```

```bash
python -m medici.api --demo     # invented listings and people; needs no keys
```

`bash init.sh` at the start of an agent session checks the issue map, lint, and tests.

## Running Medici

```bash
python -m medici.api            # your own database and settings
python -m medici.refresh        # fetch new listings now
python -m medici.batch --budget 2.50 --limit 20               # research newest listings
python -m medici.agent "Research listing 12" --budget 0.50    # asks before every save
python -m medici.network        # re-check saved people's pages
```

**Keys** — under **Profile → Keys** (no restart): Anthropic key and opt-out key for finding people;
optional logo key for company marks. Terminal env vars win: `ANTHROPIC_API_KEY`, `MEDICI_SUPPRESSION_KEY`,
`MEDICI_LOGO_KEY`. Keys sit in your account settings folder, not the database. The demo keeps no keys
and contacts nobody.

`refresh` and `network` can print a schedule with `--schedule` without installing cron.

## Building with agents

Claude Code and Cursor share [`AGENTS.md`](AGENTS.md): one issue per session, one PR, failing test
first. Claude Code can start a worktree with `claude --worktree <ID>`.

```bash
bash init.sh
python3 tools/issue_map.py complete <ID>   # only this sets `passes` on an issue
```

CI, reviewer rotation, and secrets: [`docs/github-setup.md`](docs/github-setup.md). Manual QA:
[`docs/manual-testing.md`](docs/manual-testing.md).

## Regenerating readme assets

Maintainers can refresh screenshots (demo data + invented logos, no real API keys):

```bash
make install-browser
python3 docs/assets/readme/sync_hero_crest.py   # embed web/assets/logo-96.png in hero SVGs
python3 docs/assets/readme/generate_logos.py   # rasterize emblem SVGs under brand-logos/svg/
python3 tools/capture_readme_screenshots.py
python3 tools/render_readme_svgs.py   # PNG previews of animated SVGs (tight viewBox crop)
python3 tools/capture_readme_github.py  # full-page README render (GitHub.com, else github-markdown-css)
```

## License and ground rules

Medici is in active setup. Do not commit secrets, `.env` files, real personal data, or scraped pages.
Weaken no privacy test to green a build. Details: [`AGENTS.md`](AGENTS.md).