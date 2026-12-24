# Frontend overhaul: build plan

Status: draft for the owner, 2026-12-24. No code has been written. Four questions are at the end.

## What was asked, and what I found

| Ask | What happens today | Cause |
|---|---|---|
| Scroll from anywhere | On a computer, the wheel does nothing over the role list or the page. It works only over the top bar. Measured at 1440 and 1024 px with 300 demo roles; phones are fine | `.rail` and `main` in `web/styles/app.css` are set to scroll by themselves, but nothing limits their height, so there is nothing to scroll. `overscroll-behavior: contain` then stops the wheel reaching the page |
| Company logos | Two letters, such as "BA". No image is ever requested | `web/src/app/monogram.js` was written to draw letters only, because of the rule that the browser never fetches third-party pages. PR 122 has the styles for logo images but no code that loads any. Our sources also give no company website |
| Limit the job list | Every role is drawn: 300 roles make a page about 65,000 px tall | `draw()` in `web/src/listings/listings.js` has no limit |
| Full profile, with keys | "Your facts" holds contact details, employers, schools, projects and tools. Keys can only be set in the terminal before starting Medici | No settings screen, and nowhere to store a key |

## How it will work

**Scrolling.** The page itself scrolls, so the wheel works over the open role, the margins and the top
bar. The role list stays in view beside it and scrolls when the pointer is over it. At the end of the
list the wheel carries on to the page. Phones keep one column.

**Role list.** 15 roles a page, with Previous, Next and "16-30 of 300". Search, filters and order cover
all roles, not only the page shown, and go back to page 1. Opening a role from elsewhere turns the
list to its page. Rows get shorter: logo, title, company, place, one line of tags, Save.

**Logos.** Medici's own server fetches the logo and hands it to the page, so the browser still talks
only to Medici. If there is no logo, or no logo key, the two letters stay. Only the company's name is
sent out: never a person, a role or your profile.

**Profile.** "Your facts" becomes "Profile", with four parts:

1. **About you:** name, email, phone and links, as now.
2. **Experience:** employers, schools, projects and tools, as now, with a list of what is missing.
3. **Keys:** add, replace, test or remove the Anthropic key and the logo key.
4. **Your data:** download everything Medici holds about you, or delete it.

**Rules for keys**

- After saving, the page shows only "Set" or "Not set". No part of a key is ever sent back to the
  browser, written to a log or an error, or kept in the browser.
- On Windows a key is encrypted for your Windows account (DPAPI, built in). Elsewhere it is a file
  only your account can read. It is never in the listings database, the repository or your download.
- A key set in the terminal still wins, and the page says so.
- "Test" asks the service whether it accepts the key. It sends no personal data and runs no model.
- The key that protects opt-outs (`MEDICI_SUPPRESSION_KEY`) can be created here once if there is none.
  It can never be shown, replaced or removed here: losing it would make Medici forget every opt-out.
- This is for Medici on your own computer. Hosted accounts (E13-1) need their own design.

## Issues

| Issue | Work | Main files | Done when |
|---|---|---|---|
| **E15-1** Frame | Fix scrolling. Split `app.css` so each stream has its own file. Add empty Profile, key and logo entry points | `web/index.html`, `web/styles/**`, `web/src/app/**`, `src/medici/api/**` | A browser test scrolls from the list, page, margin and top bar at 1440, 1024 and 375 px |
| **E15-2** Role list | Pages and the new role rows and cards | `web/src/listings/**`, `web/styles/listings.css` | 300 roles draw 15 rows; filters search all 300; keyboard and screen reader can change page |
| **E15-3** Logos | Look up, check and serve logos | `src/medici/logos/**`, `web/src/app/monogram.js` | Only real images under a size limit are served; any failure shows letters; the browser contacts nobody else |
| **E15-4** Key store | Store, test and remove keys; research, drafts and logos read them | `src/medici/settings/**`, `src/medici/model/config.py`, `src/medici/discovery/search.py`, `src/medici/api/**` | Tests prove no answer, log, error or download contains a key |
| **E15-5** Profile screens | The four parts above | `web/src/profile/**`, `web/src/app/facts.js`, `web/styles/profile.css` | Every state works: not set, set, set in the terminal, refused; unsaved changes still warn |
| **E15-6** Join and check | Connect the parts, download and delete, whole-app browser test | `src/medici/api/**`, `tests/e2e/**`, `docs/**`, `web/DESIGN.md` | Add a key in the page, then research a role without restarting |

These issues do not depend on E0-1, E1-1 or E1-2.

## Working in parallel

```
Step 1        Step 2 (all four at once)          Step 3

              E15-2 Role list         Cursor
E15-1 Frame > E15-3 Logos             Claude   > E15-6 Join and check
Claude        E15-4 Key store         Claude     Claude
              E15-5 Profile screens   Cursor
```

- **E15-1 goes first and alone.** Today every screen shares one 2,200-line style file and one router.
  Splitting them first is what lets four streams run without conflicts.
- **In step 2 no two streams edit the same file.** E15-1 gives keys and logos separate files under
  `src/medici/api/`, so E15-3 and E15-4 stay apart.
- **E15-5 does not wait for E15-4.** Both build to the answers below; screens use a fake until step 3.
- Each issue has its own branch and PR, reviewed by the tool that did not write it. E15-4 also gets a
  security review.
- You see the scrolling fix as soon as E15-1 merges.

**Agreed answers**

```
GET    /api/keys               {"keys": [{"name": "anthropic", "state": "set", "from": "medici"}]}
                               state: set | not_set      from: medici | terminal | null
PUT    /api/keys/{name}        {"value": "..."}  ->  the same entry, never the value
POST   /api/keys/{name}/test   {"result": "accepted" | "refused" | "unreachable"}
POST   /api/keys/{name}/delete the same entry
GET    /api/listings/{id}/logo an image, or 404 (the page shows letters)
```

`name` is `anthropic`, `logos` or `opt_outs`. `opt_outs` accepts only "create", once.

## Questions for the owner

1. **Which logo service?** Suggested: Logo.dev. It can look a company up by name, which matters
   because our sources give no website. It needs a free key and sees which companies are in your list.
   A public or commercial Medici must show a link to them on the free plan, and storing logos may need
   a paid plan, so Medici would keep none on disk. E15-3 confirms the current terms first. The
   alternative is each company's own website: no third party, but most logos would be missing.
2. **15 roles a page?** The alternative is a "Show more" button that keeps adding to the list.
3. **Is the profile complete?** The four parts are my reading of "the rest of the profile features".
4. **Close PR 122?** This plan replaces it.
