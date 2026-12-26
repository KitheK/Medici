# Design guide for the web app

How the screens are built, so whoever works on them next keeps them consistent.
`AGENTS.md` comes first. Its rules (no send button, sources on every contact, guesses labelled
unverified, no third-party fetches) override anything here.

## Layout
- `index.html`: the top bar (brand, tagline, pill navigation with icons, "Saved locally" chip with
  shield icon, theme toggle with sun or moon), then `.workspace`. That holds the role list in
  `aside#rail` and the open screen in `main#main`.
- `src/app/main.js` routes by `location.hash` to `#/listing/N`, `#/applications`, `#/profile/NAME`,
  `#/privacy`, `#/add` and `#/` (home workspace on desktop). `#/facts`
  becomes `#/profile`, and an unknown address becomes `#/`.
- The page itself scrolls, so the wheel works over the screen, the margins and the top bar. The role
  list stays beside it, scrolls when the pointer is over it, and at its end hands the wheel on.
- At 56rem and narrower it's one column: `body.at-home` shows the list, `body.at-page` the screen.
  The home dashboard in `main` is desktop-only; phones land on the role rail. Going back from a role
  returns to the same place in the list.
- "Use my preferences" above the role list applies places, remote work, and words to show or hide. The
  list always says how many roles that leaves out, beside a button that shows them all.
- The theme is changed only through `src/app/theme.js`, by the top button and by Preferences. The top
  button counts for this browser. A theme saved in Preferences applies when the app opens.
- The role page (`src/review/review.js`) has:
  - a header band (`.listing-head`) with the counts on the right (`.tally`);
  - two `.lanes`: people on one side; what fits, drafts and the description on the other;
  - `.stage-bar` at the bottom.

## Colours: three signals, one meaning each
Tokens are in `styles/app.css` under `[data-theme="light"]` and `[data-theme="dark"]`.

| Signal | Token | Tone class | Means |
| --- | --- | --- | --- |
| Strong | `--accent` (dark navy) | `tone-strong`, `.tag.strong` | Strong overlap, high confidence, all people found |
| Some or confirmed | `--good` (teal) | `tone-good`, `.tag.good` | Some overlap, medium confidence, confirmed or worked |
| Take care | `--warn` (vermilion) | `tone-warn`, `.tag.warn` | Little overlap, low confidence, unverified, last 3 days |

- Primary buttons are ink (`--ink`, the `.main` class).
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
- Put an icon beside its word, never instead of it: `h("button", {}, icon("copy"), "Copy")`.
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
- Top bar: every nav link, the local chip, and the theme control carry an icon plus visible text.

## Shared surfaces (`styles/app.css`)
Reusable patterns keep screens feeling like one product:

| Class | Use |
| --- | --- |
| `.stat-icon` / `.icon-chip` | Rounded square behind a lone icon (stat cards, emphasis) |
| `.stat-card` | Count + label tile on the home dashboard |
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
- Stat cards and rings may lift slightly on hover; never animate counts or replace words with colour
  alone.

## Home and empty states
- `#/` on desktop shows `.home`: live count cards (open roles, saved roles, active applications,
  new in two days) from `api.listings()` and local marks, then quick actions with icons.
  - Counts come from `liveCounts()` in `src/app/marks.js`: only listings still open, and
    "active" leaves out Closed.
  - The three steps are a plain list, not buttons: each happens on a role's own page.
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
  - phone at 375 px, with no sideways scrolling.
- `tests/e2e/test_browser_app.py` drives the app in Chromium, on every PR. To run it yourself:
  `make install-browser` once, then `make test-e2e`. Without the first it is skipped.
