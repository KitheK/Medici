# Medici build plan (summary)

Full plan: "Medici: build plan" on claude.ai (the source of truth for the issue backlog).

**Product.** One job posting in, one sourced outreach plan out: a suspected recruiter, two team
members, a labelled unverified email-format guess, and a one-page Jake's-format resume built from
the user's own facts. Nothing is sent automatically. Saved contacts are private per user.

**Two lanes, one review screen.**
- People lane: posting parser, fetch wrapper (robots + allowlist + rate limit), contact extractor
  with excerpt validator, score and cap (1 recruiter + 2 team), email step.
- Resume lane: fact store, JSON from the chosen AI service, LaTeX renderer, sandboxed compile, approval screen.

**Epics.** H0 setup, E0 decisions, E1 feasibility spike (gate: hit rate of about half on 30
postings), E2 walking skeleton, E3 people lane, E4 email step, E5 resume engine, E6 saved network,
E7 review screen, E8 launch checks, E9 batch runner, E10 job listings, E11 people search,
E12 drafts and editor, E13 production (accounts, hosting, billing, backups, monitoring,
cost cap, support: work for running Medici for many people, added 2026-12-23), E14 wiring and
clean-up (what was built but not reachable from the app, and bugs found by hand, added 2026-12-24), E15 and E16 frontend and profile, E17 a choice of AI services, E18 a local MCP server
(both added 2026-12-26, see `docs/providers-plan.md`).

**Listings first (December 2026).** A daily refresh collects open Canadian roles from two public
listing repositories and Medici's own job-board aggregator, so jobs no longer have to be pasted in
(pasting still works). Opening a listing finds a recruiter and two team members, guesses their
emails, and drafts an email and resume that are edited in the browser. See `docs/workstreams.md`.

**Backlog.** `issue_map.json` holds all the issues with dependencies, owners, `files_allowed` and
acceptance checks. Run `make next` to see what is ready.
