// Crisp 24×24 Lucide-style stroke icons. Self-hosted, CSP-safe. Fill only for saved bookmarks.

import { h } from "./dom.js";

const S = (d) => ["path", { d }];
const F = (d) => ["path", { d, class: "ico-fill" }];
const C = (cx, cy, r) => ["circle", { cx: String(cx), cy: String(cy), r: String(r) }];
const R = (x, y, w, h, rx = 2) => [
  "rect",
  { x: String(x), y: String(y), width: String(w), height: String(h), rx: String(rx) },
];

const SAVED_PATH = "M19 21l-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z";

const FILE_TEXT = [
  S("M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"),
  S("M14 2v4a2 2 0 0 0 2 2h4"),
  S("M10 9H8"),
  S("M16 13H8"),
  S("M16 17H8"),
];

const ENVELOPE = [
  R(2, 4, 20, 16, 2),
  S("m22 7-8.991 5.727a2 2 0 0 1-2.009 0L2 7"),
];

const SHIELD_CHECK = [
  S("M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"),
];

const TWO_USERS = [
  S("M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"),
  C(9, 7, 4),
  S("M22 21v-2a4 4 0 0 0-3-3.87"),
  S("M16 3.13a4 4 0 0 1 0 7.75"),
];

const SLIDERS = [
  S("M21 4h-7"),
  S("M10 4H3"),
  S("M21 12h-9"),
  S("M8 12H3"),
  S("M21 20h-5"),
  S("M12 20H3"),
  S("M14 2v4"),
  S("M8 10v4"),
  S("M16 18v4"),
];

const BOLT = [
  S("M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z"),
];

const SHAPES = {
  refresh: [
    S("M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"),
    S("M3 3v5h5"),
    S("M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"),
    S("M16 16h5v5"),
  ],
  roles: [R(2, 6, 20, 14, 2), S("M16 20V4a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16")],
  saved: [S(SAVED_PATH)],
  board: [R(3, 3, 18, 18, 2), S("M8 7v7"), S("M12 7v4"), S("M16 7v9")],
  new: [
    S("M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5z"),
  ],
  zap: BOLT,
  ending: [
    S("M5 22h14"),
    S("M5 2h14"),
    S("M17 22v-4.172a2 2 0 0 0-.586-1.414L12 12l-4.414 4.414A2 2 0 0 0 7 17.828V22"),
    S("M7 2v4.172a2 2 0 0 0 .586 1.414L12 12l4.414-4.414A2 2 0 0 0 17 6.172V2"),
  ],
  search: [C(11, 11, 8), S("m21 21-4.34-4.34")],
  filters: SLIDERS,
  filter: SLIDERS,
  people: TWO_USERS,
  team: TWO_USERS,
  facts: [C(12, 12, 10), C(12, 10, 3), S("M7 20.662V19a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v1.662")],
  privacy: [...SHIELD_CHECK, S("m9 12 2 2 4-4")],
  shield: [...SHIELD_CHECK, S("m9 12 2 2 4-4")],
  email: ENVELOPE,
  inbox: ENVELOPE,
  resume: FILE_TEXT,
  draft: FILE_TEXT,
  lock: [R(3, 11, 18, 10, 2), S("M7 11V7a5 5 0 0 1 10 0v4")],
  moon: [S("M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z")],
  sun: [
    C(12, 12, 4),
    S("M12 2v2"),
    S("M12 20v2"),
    S("M4.93 4.93l1.41 1.41"),
    S("M17.66 17.66l1.41 1.41"),
    S("M2 12h2"),
    S("M20 12h2"),
    S("M6.34 17.66l-1.41 1.41"),
    S("M19.07 4.93l-1.41 1.41"),
  ],
  plus: [S("M12 5v14"), S("M5 12h14")],
  external: [S("M15 3h6v6"), S("M10 14 21 3"), S("M18 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6")],
  place: [S("M20 10c0 4.993-5.539 10.193-7.399 11.799a1 1 0 0 1-1.202 0C9.539 20.193 4 14.993 4 10a8 8 0 0 1 16 0"), C(12, 10, 3)],
  location: [S("M20 10c0 4.993-5.539 10.193-7.399 11.799a1 1 0 0 1-1.202 0C9.539 20.193 4 14.993 4 10a8 8 0 0 1 16 0"), C(12, 10, 3)],
  posted: [R(3, 4, 18, 18, 2), S("M16 2v4"), S("M8 2v4"), S("M3 10h18")],
  calendar: [R(3, 4, 18, 18, 2), S("M16 2v4"), S("M8 2v4"), S("M3 10h18")],
  time: [C(12, 12, 9), S("M12 7v5l3 3")],
  clock: [C(12, 12, 9), S("M12 7v5l3 3")],
  source: [S("M12 3l8 4.5v9L12 21l-8-4.5v-9z"), S("M4 11l8 4.5L20 11")],
  recruiter: [
    C(10, 8, 3.5),
    S("M3 20a6.5 6.5 0 0 1 11-2"),
    S("M19 17.5l1.5 1.5"),
    C(17.5, 17, 2),
  ],
  copy: [R(8, 8, 13, 13, 2), S("M16 8H8a2 2 0 0 0-2 2v10")],
  copied: [R(8, 8, 13, 13, 2), S("M16 8H8a2 2 0 0 0-2 2v10"), S("m9 14 2 2 4-4")],
  yes: [C(12, 12, 9), S("m9 12 2 2 4-4")],
  check: [S("M20 6 9 17l-5-5")],
  no: [C(12, 12, 9), S("m15 9-6 6"), S("m9 9 6 6")],
  caution: [S("m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"), S("M12 9v4"), S("M12 17h.01")],
  remove: [S("M3 6h18"), S("M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"), S("M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6")],
  link: [S("M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"), S("M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71")],
  have: [S("M20 6 9 17l-5-5")],
  lack: [C(12, 12, 9), S("M8 12h8")],
  write: [S("M12 20h9"), S("M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z")],
  edit: [S("M12 20h9"), S("M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z")],
  download: [S("M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"), S("M7 10l5 5 5-5"), S("M12 15V3")],
  applied: [R(6, 6, 12, 12, 2), S("m9 12 2 2 4-4")],
  interviewing: [
    S("M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"),
    S("M8 10h.01"),
    S("M12 10h.01"),
    S("M16 10h.01"),
  ],
  offer: [
    S("M12 6.5 17 9l-5 2.5L7 9l5-2.5z"),
    S("M7 9v6l5 2.5L17 15V9"),
    S("M12 18.5V12"),
  ],
  closed: [S("M5 7h14"), S("M6 7v11a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V7"), S("M10 11.5h4")],
  map: [S("m2 7 4.41-4.41A2 2 0 0 1 7.83 2h8.34a2 2 0 0 1 1.42.59L22 7"), S("M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"), S("M10 12v8"), S("M14 12v8")],
  back: [S("m12 19-7-7 7-7"), S("M19 12H5")],
  chevron: [S("m9 18 6-6-6-6")],
  chevronRight: [S("m9 18 6-6-6-6")],
  chevronDown: [S("m6 9 6 6 6-6")],
  info: [C(12, 12, 9), S("M12 16v-4"), S("M12 8h.01")],
  sort: [S("m3 16 4 4 4-4"), S("M7 20V4"), S("m21 8-4-4-4 4"), S("M17 4v16")],
  clear: [C(12, 12, 9), S("m15 9-6 6"), S("m9 9 6 6")],
  building: [
    R(4, 2, 16, 20, 2),
    S("M9 22v-4h6v4"),
    S("M8 6h.01"),
    S("M16 6h.01"),
    S("M12 6h.01"),
    S("M12 10h.01"),
    S("M12 14h.01"),
    S("M16 10h.01"),
    S("M16 14h.01"),
    S("M8 10h.01"),
    S("M8 14h.01"),
  ],
  verified: [S("M3.85 8.62a4 4 0 0 1 4.78-4.77 4 4 0 0 1 6.74 0 4 4 0 0 1 4.78 4.78 4 4 0 0 1 0 6.74 4 4 0 0 1-4.77 4.78 4 4 0 0 1-6.75 0 4 4 0 0 1-4.78-4.77 4 4 0 0 1 0-6.76Z"), S("m9 12 2 2 4-4")],
  skills: [S("M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z")],
  match: [C(12, 12, 9), C(12, 12, 5), C(12, 12, 2)],
  empty: [R(2, 4, 20, 16, 2), S("m22 7-8.991 5.727a2 2 0 0 1-2.009 0L2 7"), S("M2 7h20")],
  star: [S("M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01z")],
  arrow: [S("M5 12h14"), S("m12 5 7 7-7 7")],
};

/** An icon by name. `filled` turns on saved-state fill for bookmarks. */
export function icon(name, { filled = false } = {}) {
  const shapes = SHAPES[name];
  if (!shapes) throw new Error(`no icon named ${name}`);
  const classes = ["icon", `icon-${name}`];
  if (filled) classes.push("is-filled");
  if (filled && name === "saved") classes.push("is-saved");
  const nodes = shapes.map(([tag, props]) => h(tag, props));
  if (filled && name === "saved") {
    nodes.unshift(h("path", { d: SAVED_PATH, class: "ico-fill" }));
  }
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
    ...nodes,
  );
}

export const ICONS = Object.keys(SHAPES);