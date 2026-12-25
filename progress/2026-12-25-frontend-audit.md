# Frontend UX audit (PR #214 + setup/phase-0)

## What we looked at

- PR #214 (`chore/people-question`): clearer people-search prompt, more answer formats, CURRENT/UNSURE status handling, `unreadable_answer` logging.
- Merged `setup/phase-0` into branch `Agent/frontend-audit-pr214-e15b` (resolved `people.py` conflict keeping PR #214 status rules).

## Audit findings (job-seeker flow)

- **Critical:** Role page two-column layout never applied — container queries targeted `.lanes.role-layout` on itself; sticky people column overlapped fit/drafts on scroll.
- Home “Saved roles” stat and spotlight save buttons did not refresh when saving from the left rail.
- People cards showed email before evidence; low-confidence directory-only contacts needed clearer copy.
- Empty search vs not-yet-searched were indistinguishable in people lane and email draft placeholder.
- Mobile tab “Resume” hid fit analysis and job description; renamed for honesty.
- Demo team roles mismatched listing 1 (Brightloom); excerpts did not look like quoted proof.

## Changes made

- `role-layout-shell` wrapper + sticky people only in wide two-column layout.
- Spotlight grid uses `auto-fill`; home `redraw` wired to rail saves.
- People step intro, post-search empty guidance, card IA (proof → email), directory caution line.
- Email editor copy when search returned nobody; applications empty state deduped.
- Demo excerpts capped at 150 chars; team index fixed with `(id - 1) % 3`.

## Next

- Land PR #214 backend separately; consider exposing `unreadable_answer` to the UI for sharper empty states.
- Optional: hide or collapse rail on non-Roles screens on desktop.