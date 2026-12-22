// Bespoke duotone line icons: a soft .ico-fill layer under crisp strokes. Nothing is fetched.

import { h } from "./dom.js";

const stroke = (d) => ["path", { d }];
const fill = (d) => ["path", { d, class: "ico-fill" }];
const ring = (cx, cy, r) => ["circle", { cx: String(cx), cy: String(cy), r: String(r) }];
const fillRing = (cx, cy, r) => ["circle", { cx: String(cx), cy: String(cy), r: String(r), class: "ico-fill" }];
const rectStroke = (x, y, width, height, rx = 2) => [
  "rect",
  { x: String(x), y: String(y), width: String(width), height: String(height), rx: String(rx) },
];
const rectFill = (x, y, width, height, rx = 2) => [...rectStroke(x, y, width, height, rx).map(([, p]) => ["rect", { ...p, class: "ico-fill" }])][0];

const SHAPES = {
  roles: [
    fill("M5 6h14a2 2 0 0 1 2 2v11H3V8a2 2 0 0 1 2-2z"),
    stroke("M5 6h14a2 2 0 0 1 2 2v11H3V8a2 2 0 0 1 2-2z"),
    stroke("M9 6V5a3 3 0 0 1 6 0v1"),
    stroke("M3 12h18"),
    stroke("M10 15h4"),
  ],
  board: [
    fill("M4 4h5v16H4zm7 5h5v11h-5zm7-3h5v14h-5z"),
    stroke("M4 4h5v16H4zm7 5h5v11h-5zm7-3h5v14h-5z"),
    stroke("M7 9v0M7 13v0M7 17v0M18 8v0M18 12v0"),
  ],
  facts: [
    fillRing(12, 8.5, 5.5),
    stroke("M6.5 21a7.5 7.5 0 0 1 11 0"),
    stroke("M8 12.5l2.5 2.5L16 9"),
    ring(12, 8.5, 3.5),
  ],
  privacy: [
    fill("M12 2.5L4 6.5v6.5c0 5 3.5 8.5 8 9.5s8-4.5 8-9.5V6.5z"),
    stroke("M12 2.5L4 6.5v6.5c0 5 3.5 8.5 8 9.5s8-4.5 8-9.5V6.5z"),
    stroke("M9 12.5h6M12 10.5v5"),
    rectStroke(8.5, 11, 7, 6, 1.5),
  ],
  lock: [rectStroke(5, 11, 14, 10), stroke("M8 11V7a4 4 0 0 1 8 0v4")],
  moon: [stroke("M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z")],
  sun: [ring(12, 12, 4), stroke("M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4")],
  refresh: [
    fill("M12 4a8 8 0 0 1 7.8 6.5"),
    stroke("M20 6v4h-4"),
    stroke("M4 18a8 8 0 0 1 7.8-6.5"),
    stroke("M4 18v-4h4"),
  ],
  plus: [stroke("M12 5v14M5 12h14")],
  search: [ring(11, 11, 7), stroke("M21 21l-4.3-4.3")],
  filters: [
    stroke("M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"),
    fillRing(15, 6, 2),
    fillRing(9, 12, 2),
    fillRing(17, 18, 2),
  ],
  star: [stroke("M12 2.8l2.8 5.9 6.4.8-4.7 4.4 1.2 6.4L12 17.2l-5.7 3.1 1.2-6.4-4.7-4.4 6.4-.8z")],
  saved: [
    fill("M7 2.5h10a2 2 0 0 1 2 2v16.5l-7-3.9-7 3.9V4.5a2 2 0 0 1 2-2z"),
    stroke("M7 2.5h10a2 2 0 0 1 2 2v16.5l-7-3.9-7 3.9V4.5a2 2 0 0 1 2-2z"),
    stroke("M12 8.5V14"),
  ],
  new: [
    fill("M12 4l2.2 6.4h6.7l-5.4 4 2.1 6.5L12 17l-5.6 3.9 2.1-6.5-5.4-4h6.7z"),
    stroke("M12 4l2.2 6.4h6.7l-5.4 4 2.1 6.5L12 17l-5.6 3.9 2.1-6.5-5.4-4h6.7z"),
    fillRing(18, 6.5, 2.2),
    ring(18, 6.5, 1.1),
    stroke("M18 4.5v1M18 8.5v1"),
  ],
  ending: [
    fill("M8 4h8l-2 4v6l-2 6-2-6V8z"),
    stroke("M8 4h8l-2 4v6l-2 6-2-6V8z"),
    stroke("M10 4V3a2 2 0 0 1 4 0v1"),
    stroke("M11 12h2"),
  ],
  external: [
    fill("M14 3h7v7"),
    stroke("M14 3h7v7M10 14L21 3"),
    stroke("M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"),
  ],
  place: [stroke("M12 22s7-6.2 7-12a7 7 0 0 0-14 0c0 5.8 7 12 7 12z"), ring(12, 10, 2.5)],
  posted: [rectStroke(3, 5, 18, 16), stroke("M16 3v4M8 3v4M3 10h18")],
  time: [ring(12, 12, 9), stroke("M12 7v5l3 2")],
  source: [stroke("M12 3l9 5-9 5-9-5z"), stroke("M3 13l9 5 9-5")],
  people: [
    fillRing(9, 8, 3.8),
    fillRing(16.5, 7, 2.8),
    stroke("M2.5 20a6.5 6.5 0 0 1 13 0"),
    stroke("M16 4.3a3.5 3.5 0 0 1 0 7.4M18.5 14.5a5.5 5.5 0 0 1 3.5 5.5"),
    stroke("M12 11.5l-2 2 4 0"),
  ],
  recruiter: [ring(10, 8, 4), stroke("M3 21a7 7 0 0 1 9.6-6.5"), ring(17.5, 17.5, 2.5), stroke("M19.3 19.3L21 21")],
  email: [rectStroke(3, 5, 18, 14), stroke("M3 7l9 6 9-6")],
  copy: [
    fill("M9 9h11v13H9z"),
    stroke("M9 9h11v13H9z"),
    stroke("M5 7h11v13a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z"),
  ],
  yes: [ring(12, 12, 9), stroke("M8 12.5l2.5 2.5L16 9.5")],
  no: [ring(12, 12, 9), stroke("M15 9l-6 6M9 9l6 6")],
  caution: [stroke("M12 3.5l9 16H3z"), stroke("M12 10v4M12 17h.01")],
  remove: [stroke("M3 6h18M8 6V4h8v2"), stroke("M6 6l1 14a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-14")],
  link: [stroke("M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"), stroke("M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1")],
  have: [stroke("M5 12.5l4.5 4.5L19 7")],
  lack: [ring(12, 12, 9), stroke("M8 12h8")],
  write: [stroke("M4 20h4L19 9l-4-4L4 16z"), stroke("M13.5 6.5l4 4")],
  resume: [stroke("M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"), stroke("M14 3v6h6M8 13h8M8 17h6")],
  download: [stroke("M12 3v12M7 10l5 5 5-5M5 21h14")],
  applied: [fill("M5 5h14v14H5z"), stroke("M5 5h14v14H5z"), stroke("M9 12.5l2.5 2.5 5-5.5")],
  interviewing: [fill("M5 5.5h14a1.5 1.5 0 0 1 1.5 1.5v9a1.5 1.5 0 0 1-1.5 1.5H9l-4 3.5V7A1.5 1.5 0 0 1 6.5 5.5z"), stroke("M5 5.5h14a1.5 1.5 0 0 1 1.5 1.5v9a1.5 1.5 0 0 1-1.5 1.5H9l-4 3.5V7A1.5 1.5 0 0 1 6.5 5.5z")],
  offer: [fill("M12 6l6.5 3.5v5L12 19l-6.5-4.5v-5z"), stroke("M12 6l6.5 3.5v5L12 19l-6.5-4.5v-5z"), stroke("M12 6v13")],
  closed: [rectStroke(3, 4, 18, 4, 1), stroke("M5 8v11a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8M10 12h4")],
  map: [ring(12, 5, 2), ring(6, 19, 2), ring(18, 19, 2), stroke("M12 7v4M12 11l-5 6M12 11l5 6")],
  back: [stroke("M19 12H5M11 18l-6-6 6-6")],
  chevron: [stroke("M9 6l6 6-6 6")],
  chevronDown: [stroke("M6 9l6 6 6-6")],
  info: [ring(12, 12, 9), stroke("M12 11v5M12 8h.01")],
  sort: [stroke("M8 9l4-4 4 4M16 15l-4 4-4-4")],
  clear: [ring(12, 12, 9), stroke("M15 9l-6 6M9 9l6 6")],
  building: [rectStroke(4, 3, 16, 18), stroke("M9 21V9h6v12"), stroke("M9 9h6M12 3v6")],
  copied: [stroke("M9 13l2 2 4-4"), rectStroke(8, 2, 12, 14, 2), stroke("M4 6a2 2 0 0 1 2-2h9")],
  verified: [stroke("M12 2l2.2 4.5 5 .7-3.6 3.5.9 5-4.5-2.4-4.5 2.4.9-5L4.8 7.2l5-.7z"), stroke("M9 12l2 2 4-4")],
  skills: [stroke("M14.5 3.5a2.1 2.1 0 0 1 3 3L8 16l-4 1 1-4z"), stroke("M13 5l6 6")],
  match: [ring(12, 12, 3), ring(12, 12, 7), ring(12, 12, 11)],
  edit: [stroke("M4 20h4L19 9l-4-4L4 16z"), stroke("M13.5 6.5l4 4")],
  draft: [
    fill("M6 4h9l5 5v13H6z"),
    stroke("M6 4h9l5 5v13H6z"),
    stroke("M15 4v5h5"),
    stroke("M4 20c2-2 4-3.5 6-4.5"),
    stroke("M8 13h6M8 17h8"),
  ],
  inbox: [stroke("M4 6h16v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6z"), stroke("M4 6l8 5 8-5")],
  shield: [fill("M12 2.5L4 6.5v5.5c0 5 3.5 8.5 8 9.5s8-4.5 8-9.5V6.5z"), stroke("M12 2.5L4 6.5v5.5c0 5 3.5 8.5 8 9.5s8-4.5 8-9.5V6.5z")],
  arrow: [stroke("M5 12h12M13 7l5 5-5 5")],
};

/** An icon by name. `filled` turns on saved-state fill for bookmarks. */
export function icon(name, { filled = false } = {}) {
  const shapes = SHAPES[name];
  if (!shapes) throw new Error(`no icon named ${name}`);
  const classes = ["icon", `icon-${name}`];
  if (filled) classes.push("is-filled");
  if (filled && name === "saved") classes.push("is-saved");
  return h(
    "svg",
    {
      class: classes.join(" "),
      viewBox: "0 0 24 24",
      fill: "none",
      stroke: "currentColor",
      "stroke-width": "1.85",
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
      "aria-hidden": "true",
      focusable: "false",
    },
    ...shapes.map(([tag, props]) => h(tag, props)),
  );
}

export const ICONS = Object.keys(SHAPES);