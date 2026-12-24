# 2026-12-24: web tests end when they finish

- `npm test` waited a minute after the last test, held open by the editor's own 60-second timers. It now
  exits once every test has finished. A failing test still fails the run.
- CI never ran the web tests; only builders did, by hand. `make test-web` is now part of `make ci` and of
  the required `ci` check.
- Still open, from the review: the email and resume editors should clear their timers when they close.
