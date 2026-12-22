# Option C frontend overwrite (2026-12-22)

## What changed

- Rebuilt `web/` around the Medici Option C demo: Playfair/Inter (self-hosted `.woff2`), giraffe logo, cobalt/teal/vermilion fit rings, feed + people/resume lanes, applications drawer, theme toggle, and local bookmarks.
- Served static assets from `web/assets/` with `font-src 'self'` in API CSP (`src/medici/api/app.py`).
- Wired interactive flows to existing `/api/*` endpoints via `web/src/app/api.js` only; copy-only outreach (no send/connect controls).
- Added mind-map hook (`web/src/map`) and privacy overlay (`web/src/legal`), plus unit tests.

## Verification

- `make ci` and `npm test --prefix web` pass on branch `Agent/medici-option-c-frontend-3d18`.

## Next

- E5-5: dedicated changed-bullet approval UI in `web/src/resume/`.
- E7-3: richer mind map / MessageHelper from payload.
- E8-2: separate opt-out page and footer links per reviewed copy.
- E7-2 / E12-3: close acceptance after human review of Option C UX in the browser.