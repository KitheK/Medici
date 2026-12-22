// Unified 24×24 icon set: 2px padding, 20×20 live area, Lucide-optical strokes. Nothing is fetched.

import { h } from "./dom.js";

const S = (d) => ["path", { d }];
const F = (d) => ["path", { d, class: "ico-fill" }];
const C = (cx, cy, r) => ["circle", { cx: String(cx), cy: String(cy), r: String(r) }];
const R = (x, y, w, h, rx = 2) => [
  "rect",
  { x: String(x), y: String(y), width: String(w), height: String(h), rx: String(rx) },
];

/** Stroke + optional soft fill duplicate for duotone badges. */
const duo = (d, { fill = true } = {}) => (fill ? [F(d), S(d)] : [S(d)]);

const SHAPES = {
  roles: duo("M8 7V6a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v1M5 8h14v11a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V8z"),
  board: [
    F("M5 5h4v14H5zm5 4h4v10h-4zm5-2h4v12h-4z"),
    S("M5 5h4v14H5zm5 4h4v10h-4zm5-2h4v12h-4z"),
    S("M7 9h0M7 12h0M7 15h0M17 8h0M17 11h0M17 14h0"),
  ],
  facts: [
    F("M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z"),
    S("M6 20v-1a6 6 0 0 1 12 0v1"),
    S("M9 12.5l2 2.5 4.5-4.5"),
    C(12, 8, 2.5),
  ],
  privacy: duo("M12 3l7 3.5v5.5c0 4.2-3 7.4-7 8.5-4-1.1-7-4.3-7-8.5V6.5L12 3z"),
  shield: duo("M12 3l7 3.5v5.5c0 4.2-3 7.4-7 8.5-4-1.1-7-4.3-7-8.5V6.5L12 3z"),
  lock: [R(5, 11, 14, 10, 2), S("M8 11V8a4 4 0 0 1 8 0v3")],
  moon: [S("M21 13.2A8 8 0 1 1 10.8 3 6.5 6.5 0 0 0 21 13.2z")],
  sun: [C(12, 12, 4), S("M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4")],
  refresh: [
    S("M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"),
    S("M3 3v5h5"),
    S("M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"),
    S("M21 21v-5h-5"),
  ],
  plus: [S("M12 5v14M5 12h14")],
  search: [C(11, 11, 7), S("M20 20l-3.5-3.5")],
  filters: [
    S("M4 6h10M18 6h2M4 12h6M16 12h4M4 18h8M14 18h6"),
    C(16, 6, 1.75),
    C(10, 12, 1.75),
    C(18, 18, 1.75),
  ],
  filter: [
    S("M4 6h10M18 6h2M4 12h6M16 12h4M4 18h8M14 18h6"),
    C(16, 6, 1.75),
    C(10, 12, 1.75),
    C(18, 18, 1.75),
  ],
  star: [S("M12 3.2l2.4 5.1 5.7.7-4.1 3.9 1.1 5.6L12 16l-5.1 2.5 1.1-5.6-4.1-3.9 5.7-.7z")],
  saved: duo("M19 21l-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"),
  new: duo("M13 3L4 14h7l-1 7 9-11h-7l1-7z", { fill: true }),
  zap: [S("M13 3L4 14h7l-1 7 9-11h-7l1-7z")],
  ending: [
    F("M7 4h10v4l-2 3v5l-3 4-3-4v-5l-2-3z"),
    S("M7 4h10v4l-2 3v5l-3 4-3-4v-5l-2-3z"),
    S("M9 4V3a3 3 0 0 1 6 0v1"),
    S("M11 11h2"),
  ],
  external: [S("M15 3h6v6M10 14L21 3"), S("M18 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6")],
  place: duo("M12 21s6.5-5.2 6.5-11a6.5 6.5 0 0 0-13 0C5.5 15.8 12 21 12 21z"),
  location: duo("M12 21s6.5-5.2 6.5-11a6.5 6.5 0 0 0-13 0C5.5 15.8 12 21 12 21z"),
  posted: [R(4, 5, 16, 14, 2), S("M16 3v2M8 3v2M4 9h16")],
  calendar: [R(4, 5, 16, 14, 2), S("M16 3v2M8 3v2M4 9h16")],
  time: [C(12, 12, 8), S("M12 8v4l2.5 2")],
  clock: [C(12, 12, 8), S("M12 8v4l2.5 2")],
  source: [S("M12 3l8 4.5v9L12 21 4 16.5v-9z"), S("M4 11l8 4.5L20 11")],
  people: [
    F("M9 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6z"),
    S("M3 20v-1a5 5 0 0 1 10 0v1"),
    S("M17 6.5a2.5 2.5 0 1 0 0 5"),
    S("M21 20v-1a4 4 0 0 0-3-3.87"),
  ],
  team: [
    F("M9 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6z"),
    S("M3 20v-1a5 5 0 0 1 10 0v1"),
    S("M17 6.5a2.5 2.5 0 1 0 0 5"),
    S("M21 20v-1a4 4 0 0 0-3-3.87"),
  ],
  recruiter: [C(10, 8, 3.5), S("M3 20a6.5 6.5 0 0 1 11-2"), C(17.5, 17, 2.5), S("M19 17.5L21 19")],
  email: [R(4, 6, 16, 12, 2), S("M4 8l8 5 8-5")],
  copy: duo("M16 8H8a2 2 0 0 0-2 2v10h10V8z", { fill: true }).concat([
    S("M6 6h10a2 2 0 0 1 2 2v10"),
  ]),
  yes: [C(12, 12, 8), S("M8 12.5l2.5 2.5 5.5-5.5")],
  check: [S("M8 12.5l2.5 2.5 5.5-5.5")],
  no: [C(12, 12, 8), S("M15 9l-6 6M9 9l6 6")],
  caution: [S("M12 4.5l8 14H4z"), S("M12 10v3M12 16.5h.01")],
  remove: [S("M4 7h16M9 7V5h6v2"), S("M7 7l1 12h8l1-12")],
  link: [S("M10 14a3.5 3.5 0 0 0 5 0l2.5-2.5a3.5 3.5 0 0 0-5-5L12 8.5"), S("M14 10a3.5 3.5 0 0 0-5 0L6.5 12.5a3.5 3.5 0 0 0 5 5L10 15.5")],
  have: [S("M5.5 12.5L10 17l8.5-8.5")],
  lack: [C(12, 12, 8), S("M8 12h8")],
  write: [S("M4 20h3.5L19 8.5 15.5 5 4 16.5z"), S("M13.5 5.5l3 3")],
  resume: [...duo("M8 4h7l5 5v11H8z"), S("M13 4v5h5"), S("M10 13h6M10 16.5h5")],
  download: [S("M12 4v10M8.5 10.5L12 14l3.5-3.5"), S("M5 19h14")],
  applied: duo("M6 6h12v12H6z"),
  interviewing: duo("M6 6.5h11a1.5 1.5 0 0 1 1.5 1.5v7.5a1.5 1.5 0 0 1-1.5 1.5H9L5 20v-3.5V8A1.5 1.5 0 0 1 6.5 6.5z"),
  offer: duo("M12 6.5l5.5 3v6L12 19l-5.5-3.5v-6z"),
  closed: [S("M5 7h14"), S("M6 7v11a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V7"), S("M10 11.5h4")],
  map: [C(12, 5, 1.75), C(6.5, 18, 1.75), C(17.5, 18, 1.75), S("M12 7v3.5M12 10.5L8 17M12 10.5l4 6.5")],
  back: [S("M19 12H6M11 17l-5-5 5-5")],
  chevron: [S("M9 7l5 5-5 5")],
  chevronRight: [S("M9 7l5 5-5 5")],
  chevronDown: [S("M7 10l5 5 5-5")],
  info: [C(12, 12, 8), S("M12 11v4M12 8h.01")],
  sort: [S("M8 9l4-4 4 4M16 16l-4 4-4-4")],
  clear: [C(12, 12, 8), S("M15 9l-6 6M9 9l6 6")],
  building: [R(5, 4, 14, 16, 2), S("M10 20V10h4v10"), S("M10 10h4"), S("M12 4v4")],
  copied: [R(7, 3, 13, 15, 2), S("M5 7h10a2 2 0 0 1 2 2v9"), S("M9 12.5l2 2 4-4")],
  verified: [S("M12 3l2.5 4.5 5.2.6-3.8 3.7.9 5.2L12 15l-4.8 2.5.9-5.2L4.3 8.1l5.2-.6z"), S("M9 12l2 2 4-4")],
  skills: [S("M14.5 4.5a2 2 0 0 1 3 3L7.5 17.5 3 19l1.5-4.5z"), S("M13.5 5.5l5 5")],
  match: [C(12, 12, 2.5), C(12, 12, 6), C(12, 12, 9.5)],
  edit: [S("M4 20h3.5L19 8.5 15.5 5 4 16.5z"), S("M13.5 5.5l3 3")],
  draft: [...duo("M7 4h8l4 4v13H7z"), S("M15 4v4h4"), S("M10 13h6M10 16h7")],
  inbox: duo("M5 6h14v11a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V6z"),
  empty: duo("M5 6h14v11a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V6z"),
  arrow: [S("M5 12h12M14 8.5l4.5 3.5L14 15.5")],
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
      "stroke-width": "1.75",
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
      "aria-hidden": "true",
      focusable: "false",
    },
    ...shapes.map(([tag, props]) => h(tag, props)),
  );
}

export const ICONS = Object.keys(SHAPES);