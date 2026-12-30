# Medici

Turn one job posting into a sourced outreach plan: a suspected recruiter, two team members, a
labelled unverified email-format guess, and a one-page Jake's-format resume built only from your
own facts. Medici never sends anything for you.

Status: Phase 0 setup. See `docs/build-plan.md`, `progress/` and `issue_map.json`.

## Quick start

```bash
make install   # editable install with dev tools
make ci        # lint, tests, privacy tests, issue-map validation
make next      # which issue is ready to build
```

## Running it

```bash
python -m medici.api --demo     # the app with invented data; needs no keys
python -m medici.api            # the app with your own data
python -m medici.refresh        # fetch new listings now
python -m medici.batch --budget 2.50 --limit 20               # research the newest listings
python -m medici.agent "Research listing 12" --budget 0.50    # asks before every save
python -m medici.network        # check your saved people's pages again
python -m medici.compare postings.json --rehearse  # compare the AI services on your postings; free without a key
python -m medici.mcp --show-setup                  # connect an AI app on this computer: docs/mcp.md
```

Add your keys in the app, under Profile, then Keys: no restart is needed. They are kept in your
account's settings folder, never in the database. On the same page
you choose which AI service writes and which searches the web: Anthropic, OpenAI, or Gemini for writing only.
Finding people needs a key for each service you chose and the opt-out key, which Medici makes for you; a missing
one is named before anything is fetched. You can set `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`,
`MEDICI_SUPPRESSION_KEY`, `MEDICI_MODEL_PROVIDER` and `MEDICI_SEARCH_PROVIDER` in the terminal
instead, and those win. Your profile also holds the facts and preferences Medici uses, with a download and a delete button
for all of it. `MEDICI_LOGOS=off` turns company logos off. The demo keeps no keys and contacts nobody.

The budget is Medici's own estimate, not the real bill. `refresh` and
`network` print a schedule with `--schedule` and install nothing.

## Building with agents

Claude Code and Cursor share `AGENTS.md`. One issue per session, in its own worktree:

```bash
claude --worktree E2-3      # Claude Code
bash init.sh                # health check at the start of every session
python3 tools/issue_map.py complete E2-3   # only this sets `passes`
```

## CI, builders and reviewers

Claude Code and Cursor build different issues at the same time and review each other's PRs.
Setup, secrets, the queue and the test layers are in `docs/github-setup.md`; manual testing is in
`docs/manual-testing.md`.

## Where things live

`docs/architecture.md` maps each area to its folder and issues. Each folder has an `AGENTS.md` guide.
GitHub issues are generated from `issue_map.json` by `python3 -m tools.sync_github`.

## Ground rules

Public pages only, no LinkedIn scraping, no auto-sending, at most 3 people per job, 30-day expiry
for unsaved results, opt-outs stored as HMACs. Details in `AGENTS.md`.
