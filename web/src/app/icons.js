// Line icons, drawn here so nothing is fetched. Each sits beside a word, never in place of one,
// so it is hidden from screen readers.

import { h } from "./dom.js";

const P = (d) => ["path", { d }];
const C = (cx, cy, r) => ["circle", { cx: String(cx), cy: String(cy), r: String(r) }];
const R = (x, y, width, height, rx = 2) => [
  "rect",
  { x: String(x), y: String(y), width: String(width), height: String(height), rx: String(rx) },
];

const SHAPES = {
  roles: [R(2, 7, 20, 14), P("M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2"), P("M2 13h20")],
  board: [R(3, 3, 18, 18), P("M8 7v7M12 7v4M16 7v9")],
  facts: [C(12, 8, 4), P("M4 21v-1a7 7 0 0 1 16 0v1")],
  privacy: [P("M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z")],
  lock: [R(5, 11, 14, 10), P("M8 11V7a4 4 0 0 1 8 0v4")],
  moon: [P("M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z")],
  sun: [C(12, 12, 4), P("M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4")],
  refresh: [P("M21 12a9 9 0 0 1-15.5 6.3L3 16"), P("M3 12a9 9 0 0 1 15.5-6.3L21 8"), P("M21 3v5h-5M3 21v-5h5")],
  plus: [P("M12 5v14M5 12h14")],
  search: [C(11, 11, 7), P("M21 21l-4.3-4.3")],
  filters: [P("M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"), C(15, 6, 2), C(9, 12, 2), C(17, 18, 2)],
  star: [P("M12 2.8l2.8 5.9 6.4.8-4.7 4.4 1.2 6.4L12 17.2l-5.7 3.1 1.2-6.4-4.7-4.4 6.4-.8z")],
  ending: [
    P("M12 21c-3.8-4.8-6-7.6-6-11a6 6 0 0 1 12 0c0 3.4-2.2 6.2-6 11z"),
    P("M12 14.5c1.4-1.8 2-3.2 2-4.5a2 2 0 0 0-4 0c0 1.3.6 2.7 2 4.5z"),
  ],
  external: [P("M15 3h6v6M10 14L21 3"), P("M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6")],
  place: [P("M12 22s7-6.2 7-12a7 7 0 0 0-14 0c0 5.8 7 12 7 12z"), C(12, 10, 2.5)],
  posted: [R(3, 5, 18, 16), P("M16 3v4M8 3v4M3 10h18")],
  time: [C(12, 12, 9), P("M12 7v5l3 2")],
  source: [P("M12 3l9 5-9 5-9-5z"), P("M3 13l9 5 9-5")],
  people: [C(9, 8, 3.5), P("M2.5 20a6.5 6.5 0 0 1 13 0"), P("M16 4.3a3.5 3.5 0 0 1 0 7.4M18 14.6a6.5 6.5 0 0 1 3.5 5.4")],
  new: [
    C(12, 12, 2.2),
    P("M12 5v2.2M12 16.8V19M5.1 5.1l1.55 1.55M17.35 17.35l1.55 1.55M5.1 18.9l1.55-1.55M17.35 6.65l1.55-1.55"),
    P("M19 12h2.2M2.8 12H5"),
  ],
  recruiter: [C(10, 8, 4), P("M3 21a7 7 0 0 1 9.6-6.5"), C(17.5, 17.5, 2.5), P("M19.3 19.3L21 21")],
  email: [R(3, 5, 18, 14), P("M3 7l9 6 9-6")],
  copy: [R(8, 8, 13, 13), P("M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3")],
  yes: [C(12, 12, 9), P("M8 12.5l2.5 2.5L16 9.5")],
  no: [C(12, 12, 9), P("M15 9l-6 6M9 9l6 6")],
  caution: [P("M12 3.5l9 16H3z"), P("M12 10v4M12 17h.01")],
  remove: [P("M3 6h18M8 6V4h8v2"), P("M6 6l1 14a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-14")],
  link: [P("M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"), P("M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1")],
  have: [P("M5 12.5l4.5 4.5L19 7")],
  lack: [C(12, 12, 9), P("M8 12h8")],
  write: [P("M4 20h4L19 9l-4-4L4 16z"), P("M13.5 6.5l4 4")],
  resume: [P("M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"), P("M14 3v6h6M8 13h8M8 17h6")],
  download: [P("M12 3v12M7 10l5 5 5-5M5 21h14")],
  applied: [R(3, 3, 18, 18), P("M8 12l3 3 5-6")],
  interviewing: [P("M21 12a8 8 0 0 1-11.6 7.1L3 21l1.9-6.4A8 8 0 1 1 21 12z")],
  offer: [C(12, 9, 6), P("M8.5 14l-1.5 7 5-3 5 3-1.5-7")],
  closed: [R(3, 4, 18, 4, 1), P("M5 8v11a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8M10 12h4")],
  map: [C(12, 5, 2), C(6, 19, 2), C(18, 19, 2), P("M12 7v4M12 11l-5 6M12 11l5 6")],
  back: [P("M19 12H5M11 18l-6-6 6-6")],
  chevron: [P("M9 6l6 6-6 6")],
  chevronDown: [P("M6 9l6 6 6-6")],
  info: [C(12, 12, 9), P("M12 11v5M12 8h.01")],
  sort: [P("M8 9l4-4 4 4M16 15l-4 4-4-4")],
  clear: [C(12, 12, 9), P("M15 9l-6 6M9 9l6 6")],
  building: [R(4, 3, 16, 18), P("M9 21V9h6v12"), P("M9 9h6M12 3v6")],
  saved: [P("M7 3.5h10a1.5 1.5 0 0 1 1.5 1.5V20l-6.5-3.75L5.5 20V5a1.5 1.5 0 0 1 1.5-1.5z")],
  copied: [R(8, 2, 12, 14, 2), P("M4 6a2 2 0 0 1 2-2h9"), P("M9 14l2 2 4-4")],
  verified: [P("M12 2l2.2 4.5 5 .7-3.6 3.5.9 5-4.5-2.4-4.5 2.4.9-5L4.8 7.2l5-.7z"), P("M9 12l2 2 4-4")],
  skills: [P("M14.5 3.5a2.1 2.1 0 0 1 3 3L8 16l-4 1 1-4z"), P("M13 5l6 6")],
  match: [C(12, 12, 3), C(12, 12, 7), C(12, 12, 11)],
  edit: [P("M4 20h4L19 9l-4-4L4 16z"), P("M13.5 6.5l4 4")],
  draft: [P("M14 3H6a2 2 0 0 0-2 2v14h12V9z"), P("M14 3v6h6"), P("M8 13h5M8 17h8")],
  inbox: [P("M4 6h16v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6z"), P("M4 6l8 5 8-5")],
  shield: [P("M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z")],
};

/** An icon by name: see SHAPES. `filled` fills it, for a bookmark that is on. */
export function icon(name, { filled = false } = {}) {
  const shapes = SHAPES[name];
  if (!shapes) throw new Error(`no icon named ${name}`);
  return h(
    "svg",
    {
      class: filled ? `icon icon-${name} is-filled` : `icon icon-${name}`,
      viewBox: "0 0 24 24",
      fill: "none",
      stroke: "currentColor",
      "stroke-width": "1.9",
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
      "aria-hidden": "true",
      focusable: "false",
    },
    ...shapes.map(([tag, props]) => h(tag, props)),
  );
}

export const ICONS = Object.keys(SHAPES);
