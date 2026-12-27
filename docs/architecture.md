# Architecture map

Where each part of the system lives, which issues build it, and the guide an agent should read first.
Every folder below has an `AGENTS.md` saying what to produce there.

```
posting text ──► src/medici/posting ─┐
                                     ├─► src/medici/crawl ─► contacts ─► scoring ─► api ─► web/
company domain ─► src/medici/fetch ──┘        (E3-1)         (E2-4)      (E3-2)    (E7-1)
                                                   └─► email (E4-1, E4-2) ─────────────┘
profile ─► resume/schema ─► resume/prompt ─► resume/render ─► resume/compile ─► web/src/resume
                (E5-1)           (E5-2)           (E5-3)           (E5-4)            (E5-5)
profile (E15-5, E15-8, E15-9): facts, preferences, download, deletion · settings (E15-3): keys · logos (E15-4)
one list of AI services (E17-1) ─► model: anthropic, openai, gemini ─► discovery: web search (not gemini)
web app and terminal ─► the stages above · any AI app ─► mcp (E18-2) ─► tools (E18-1) ─► the same stages
store (E2-5) · optout (E3-4) · network (E6-x) · logging (E3-3) · batch (E9-x) · agent (E9-2)
```

| Area | Folder | Issues | Owner |
|---|---|---|---|
| Model client and the AI services | `src/medici/model` | E2-1, E2-7, E17-1 to E17-3 | Claude Code |
| Posting parser | `src/medici/posting` | E2-2 | Claude Code |
| Fetch wrapper | `src/medici/fetch` | E2-3 | Claude Code |
| Contact extractor | `src/medici/contacts` | E2-4 | Claude Code |
| Storage, expiry, suppression | `src/medici/store`, `migrations` | E2-5, E3-5, E8-1 | Claude Code |
| CLI review card | `src/medici/cli` | E2-6, E2-8 | Claude Code |
| Crawl | `src/medici/crawl` | E3-1 | Claude Code |
| Scoring and cap | `src/medici/scoring` | E3-2 | Claude Code |
| Log hygiene, injection tests | `src/medici/logging`, `tests/privacy` | E3-3 | Claude Code |
| Opt-out | `src/medici/optout` | E3-4, E3-5 | Claude Code |
| Email step | `src/medici/email` | E4-1, E4-2 | Claude Code |
| Resume engine | `src/medici/resume/*`, `templates` | E5-1 to E5-4 | Claude Code |
| Saved network | `src/medici/network` | E6-1 to E6-3 | Claude Code |
| API | `src/medici/api` | E7-1 | Claude Code |
| Frontend and profile | `src/medici/logos`, `src/medici/settings`, `src/medici/profile`, `web/src/profile` | E15-1 to E15-10 | Both |
| Web | `web/src/*` | E7-2, E12-3 | Claude Code |
| Web, later | `web/src/*` | E5-5, E7-3, E8-2 | Cursor |
| Listings store | `src/medici/listings` | E10-1 | Claude Code |
| Listing sources | `src/medici/sources/lists`, `src/medici/sources/boards` | E10-2, E10-3 | Claude Code |
| Refresh and schedule | `src/medici/refresh` | E10-4 | Claude Code |
| People search | `src/medici/discovery`, `src/medici/research` | E11-1, E11-2 | Claude Code |
| Drafts | `src/medici/drafts`, `src/medici/resume/edit`, `web/src/editor` | E12-1 to E12-3 | Claude Code |
| Shared tools and local MCP server | `src/medici/tools`, `src/medici/mcp` | E18-1 to E18-3 | Claude Code |
| Compare the AI services | `src/medici/compare` | E17-5, E17-7 | Claude Code |
| Batch and agent | `src/medici/batch`, `src/medici/agent` | E9-1 to E9-3 | Claude Code |
| Decisions, data map, legal | `docs/` | E0-1, E0-2, E1-1, E1-2, E8-3 | You |
