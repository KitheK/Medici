# 2026-12-25: #214 and #215 joined with main

- #215 (frontend audit) holds #214 (clearer people question). Both are merged here with their own commits.
- #215 renamed the phone tab "Resume" to "Fit & drafts"; the browser test now looks for that.
- #214's failing check was a rare fault in the logo worker, not in #214: a logo saved just as the page asked
  was looked up, and paid for, twice. Fixed with a test.
