# Design guide for the web app

How the screens are built, so whoever works on them next keeps them consistent.
`AGENTS.md` comes first. Its rules (no send button, sources on every contact, guesses labelled
unverified, no third-party fetches) override anything here.

## Layout
- `index.html`: the top bar (brand, tagline, navigation, "Saved locally", theme), then
  `.workspace`. That holds the role list in `aside#rail` and the open screen in `main#main`.
- `src/app/main.js` routes by `location.hash` to `#/listing/N`, `#/applications`, `#/facts`,
  `#/privacy`, `#/add` and `#/` (welcome).
- At 56rem and narrower it's one column: `body.at-home` shows the list, `body.at-page` the screen.
- The role page (`src/review/review.js`) has:
  - a header band (`.listing-head`) with the counts on the right (`.tally`);
  - two `.lanes`: people on one side; skills, drafts and the description on the other;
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
- Every number shown is a count: skills named in both the posting and Your facts, people found,
  days left.
- No percentages, scores or predictions of anyone's chances (see `src/app/skills.js` and
  `overlap()` in `src/review/review.js`).
- Rings and bars come from `src/app/ring.js`. The page's security policy blocks inline styles,
  so the fill is set by a `data-step` (0 to 20) class.

## Icons
- `src/app/icons.js` has line icons on a 24 by 24 grid, drawn with `stroke: currentColor`.
- Put an icon beside its word, never instead of it: `h("button", {}, icon("copy"), "Copy")`.
- Icons are `aria-hidden`.
- Add a new shape to `SHAPES` rather than fetching icon files. Name it by meaning (`applied`,
  `caution`), not by drawing.
- Don't name an icon "send", "message" or "connect": the rules test forbids those words as
  labels.

## Type
- Inter for everything. Playfair Display only for the "Medici" wordmark (`.wordmark`); its font
  file holds only those letters.
- Small upper-case labels use `.eyebrow`.

## Checking a change
- `npm test --prefix web`: the fake DOM in `tests/support/dom.js` supports SVG.
- Then `python -m medici.api --demo` in the browser:
  - desktop at 1440 px, light and dark;
  - phone at 375 px, with no sideways scrolling.
