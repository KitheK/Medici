# Design guide for the web app

How the screens are built, so whoever works on them next keeps them consistent.
`AGENTS.md` comes first. Its rules (no send button, sources on every contact, guesses labelled
unverified, no third-party fetches) override anything here.

## Layout
- `index.html`: `.nav-rail` (brand, the five places, "Paste a job", the "Saved locally" chip, the theme button) beside
  `main#main`.
- `src/app/main.js` routes by `location.hash` to `#/listing/N`, `#/applications`, `#/saved`, `#/profile/NAME`,
  `#/privacy`, `#/add` and `#/`. `#/` and `#/listing/N` are one screen, the job board: `src/listings/board.js` puts the
  search on top, the role list in `aside#rail` and the open role in `.job-detail`. `#/facts` becomes `#/profile`, and an
  unknown address becomes `#/`.
- The page itself scrolls, so the wheel works over the screen and the margins. The role list stays beside the open role,
  scrolls when the pointer is over it, and at its end hands the wheel on.
- Parts follow the room they have, not the window: `.job-detail` is a container, the search row wraps, and the cards fill
  as many columns as fit.
- "Matches" above the role list applies the places, remote work and words from Preferences. The list then says how many
  roles that leaves out, beside a button that shows them all.

### A phone, or a window of 56rem and narrower (`styles/phone.css`)
- The five places are a bar along the bottom, always in reach. Paste a job and the theme are at the top.
- The list and the open role are never both shown. An open role hides the search. Going back returns to the same place in
  the list.
- The places, the three views, the filters, refresh, the theme, Save and the parts of a role show **only their icon**. The
  tracker's icon also has its count. Wrap such a word in `word()` from `src/app/dom.js`: phone.css takes it off the
  screen and a screen reader still reads it. Never leave the word out, and never use `display: none` on it.
- What is pressed is at least 44px high, set in px: a `rem` is 14px here.

- The theme is changed only through `src/app/theme.js`, by the top button and by Preferences. The top
  button counts for this browser. A theme saved in Preferences applies when the app opens.
- The role page (`src/review/review.js`) has:
  - a header band (`.listing-head`) with the counts on the right (`.tally`);
  - three parts, `.lanes`: what fits and the description, people, drafts. A phone shows them as tabs;
  - `.stage-bar` at the bottom.

## Colours: three signals, one meaning each
Tokens are in `styles/app.css` under `[data-theme="light"]` and `[data-theme="dark"]`.

| Signal | Token | Tone class | Means |
| --- | --- | --- | --- |
| Strong | `--accent` (blue) | `tone-strong`, `.tag.strong` | Strong overlap, high confidence, all people found |
| Some or confirmed | `--good` (teal) | `tone-good`, `.tag.good` | Some overlap, medium confidence, confirmed or worked |
| Take care | `--warn` (vermilion) | `tone-warn`, `.tag.warn` | Little overlap, low confidence, unverified, last 3 days |

- Primary buttons, links, rings and what is selected are blue (`--ink` and `--accent`, the same colour today).
- Every pair of text and background has a contrast of at least 4.5 to 1, in both themes (`web/tests/app/styles.test.js`).
- Don't add a fourth signal colour. Don't use colour alone: every signal also has a word.

## Numbers
- Every number shown is a count: skills named in both the posting and the profile, people found,
  days left.
- No percentages, scores or predictions of anyone's chances (see `src/review/fit.js` and
  `overlap()` in `src/review/review.js`).
- Rings and bars come from `src/app/ring.js`. The page's security policy blocks inline styles,
  so the fill is set by a `data-step` (0 to 20) class.

## What fits a role
- `src/review/fit.js` shows the server's comparison (`/api/listings/{id}/fit`). The count of skills in
  the header comes from the same answer. No words are compared in the browser.
- Levels are "Strong match" (`strong`), "Some match" (`good`) and "No shared words" (a plain tag, not
  `warn`: it is not a fault). The page says once that this is a match of words, not a prediction.
- Every part of the profile is listed, in its own order. Points fold away under their part, and a
  profile of more than four parts starts folded. Nothing is left out because it did not match.

## Keys
- `src/profile/service.js` comes first on the page: who writes and who searches the web, saved with one
  button. `src/profile/keys.js` has one card for each key.
- A card says what its key is used for now. A chosen service without a key gets a notice in the first part,
  with a button that goes to its card.
- A service with conditions shows them, from the API, beside a box to tick before it can be saved.
- What the terminal sets is shown as text, with where to change it. It is never a disabled control.
- `toProfile()` in `src/profile/link.js` links a refused request to the key it names; the card's field
  takes the focus.

## Icons
- `src/app/icons.js` holds the product icon set: crisp Lucide-style strokes on a 24×24 grid (`1.75px`,
  round caps/joins, `stroke: currentColor`), `aria-hidden="true"`. Only saved bookmarks use `.ico-fill`.
- Put an icon beside its word, not instead of it (a phone hides some words: see above): `h("button", {}, icon("copy"), "Copy")`.
- Add a new shape to `SHAPES` rather than fetching icon files. Name it by meaning (`applied`,
  `caution`, `inbox`), not by drawing.
- Don't name an icon `send`, `message` or `connect`: `tests/app/rules.test.js` and
  `tests/app/icons.test.js` forbid those names.

### Icon catalog (grouped by use)

| Group | Names |
| --- | --- |
| Shell navigation | `roles`, `board`, `facts`, `privacy`, `back`, `chevron`, `chevronDown`, `sun`, `moon` |
| Listings & filters | `search`, `filters`, `sort`, `clear`, `refresh`, `plus`, `saved`, `new`, `ending`, `posted`, `time`, `place`, `building`, `external`, `source` |
| People & trust | `people`, `recruiter`, `email`, `link`, `caution`, `verified`, `yes`, `no`, `info`, `shield`, `lock`, `remove` |
| Skills & overlap | `skills`, `match`, `have`, `lack` |
| Drafts & files | `write`, `draft`, `resume`, `download`, `edit`, `copy`, `copied` |
| Applications | `applied`, `interviewing`, `offer`, `closed`, `map` |
| Empty & status | `inbox` |

- Filled treatment: pass `{ filled: true }` to `icon()` for on-states (e.g. a saved bookmark).
- Every nav link, the local chip and the theme control carry an icon and a word.

## Shared surfaces (`styles/app.css`)
Reusable patterns keep screens feeling like one product:

| Class | Use |
| --- | --- |
| `.stat-icon` / `.icon-chip` | Rounded square behind a lone icon (stat cards, emphasis) |
| `.empty-card` | Soft panel for welcome copy and empty states |
| `.badge-pill` | Compact status chips (e.g. Saved locally) |
| `.btn-ghost` | Low-emphasis buttons that still get hover/focus affordance |
| `.copied-state` | Brief good-colour confirmation after a copy action |
| `.stage-pill` | Application stage with word + optional icon |

## Motion and focus
- Interactive controls use short transitions (~0.12–0.15s) on background, border, and subtle
  `scale(0.98)` on `:active`.
- `:focus-visible` uses a 3px `--accent` outline with offset; don't remove focus rings from pills
  or buttons.
- Cards may lift slightly on hover; never animate counts or replace words with colour
  alone.

## Home and empty states
- Two controls for the same thing on one page (the two Save buttons on a role page) must redraw
  together.
- A group of choices drawn as buttons (the stage picker) is a radio group: Tab reaches the chosen
  one, and the arrow keys, Home and End move the choice.
- Empty lists elsewhere use `.empty` / `.empty-card` with an icon, headline, and one clear next
  step (never a dead end).
- Horizontal overflow is forbidden: `html` and `body` use `overflow-x: clip`; test at 1440px and
  375px.

## Type
- Inter for everything. Playfair Display only for the "Medici" wordmark (`.wordmark`); its font
  file holds only those letters.
- Small upper-case labels use `.eyebrow`.

## Checking a change
- `npm test --prefix web`: the fake DOM in `tests/support/dom.js` supports SVG.
- Then `python3 -m medici.api --demo` in the browser:
  - desktop at 1440 px, light and dark;
  - phone at 320, 375 and 430 px, with no sideways scrolling.
- `tests/e2e/test_browser_app.py` drives the app in Chromium, on every PR. To run it yourself:
  `make install-browser` once, then `make test-e2e`. Without the first it is skipped.
