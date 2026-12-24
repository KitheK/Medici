# 2026-12-24: web tests end when they finish

- `npm test` waited a minute after the last test, held open by the editor's own 60-second timers. It now
  exits once every test has finished. A failing test still fails the run.
