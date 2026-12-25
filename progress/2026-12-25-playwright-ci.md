# 2026-12-25: the browser test runs in CI

- Playwright (1.63.0, pinned with a lockfile in `tests/e2e/browser`) is a test-only dependency the owner approved.
- CI sets `MEDICI_REQUIRE_BROWSER=1`, so a missing browser fails the `e2e` job instead of skipping the test.
- The app and `web/` still use no npm package.
