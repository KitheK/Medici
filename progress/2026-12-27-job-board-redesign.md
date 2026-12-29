# 2026-12-27: Job board frontend redesign

## What changed
- Replaced the old top-bar + stat-card home workspace with a Jobright/Simplify-style shell: slim left nav rail (logo + Playfair wordmark kept), full-width job board with search toolbar, and master–detail split pane (`#/`, `#/listing/:id`).
- Refreshed light/dark tokens to cool white / deep slate canvases with emerald accents; job cards show skill-overlap rings (plain counts), freshness, and bookmark controls.
- Role detail uses three tabs: Overview & fit, People & proof, Drafts & resume; stage picker stays in the header on the board layout.
- Updated web unit tests, e2e tab name, and added `tests/e2e/browser/capture-screenshots.cjs` for visual artifacts.

## Verification
- `make ci` (lint, unit, integration, e2e, web, privacy, issue-map validate) passes.
- Playwright screenshots under `/opt/cursor/artifacts/medici-job-board/`.

## Next
- User review of visual polish on real listing volume; optional Columns/List toggle on tracker if desired.