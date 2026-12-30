// Start the page. A slim nav rail stays on the left; the address after # opens the main stage.

import { mountApplications } from "../applications/applications.js";
import { mountOptOut } from "../legal/optout.js";
import { mountProfile } from "../profile/index.js";
import { mountPrivacy } from "../legal/privacy.js";
import { mountJobBoard } from "../listings/board.js";
import { mountPaste } from "../listings/paste.js";
import { mountSaved } from "../saved/saved.js";
import { rightAddress } from "./address.js";
import { createApi } from "./api.js";
import { brand } from "./brand.js";
import { h, word } from "./dom.js";
import { icon } from "./icons.js";
import { createMarks } from "./marks.js";
import { useTheme, watchTheme } from "./theme.js";

const api = createApi();
const filters = {};
const marks = createMarks();
const main = document.getElementById("main");
const go = (hash) => {
  location.hash = hash;
};

document.getElementById("brand").replaceWith(brand());

const NAV_ICONS = {
  "#/": "roles",
  "#/applications": "board",
  "#/saved": "people",
  "#/profile": "facts",
  "#/privacy": "privacy",
};
for (const tab of document.querySelectorAll(".nav-rail nav a")) {
  tab.prepend(icon(NAV_ICONS[tab.getAttribute("href")]));
}
document.getElementById("nav-paste")?.prepend(icon("plus"));
const localChip = document.querySelector(".local-chip");
if (localChip) localChip.prepend(icon("shield"));

let theme = null;
const themeButton = document.getElementById("theme");
watchTheme((mode) => {
  theme = mode;
  themeButton.replaceChildren(icon(mode === "dark" ? "sun" : "moon"), word(mode === "dark" ? "Light" : "Dark"));
  themeButton.setAttribute("aria-label", mode === "dark" ? "Use light colours" : "Use dark colours");
});
themeButton.addEventListener("click", () => useTheme(theme === "dark" ? "light" : "dark", "button"));
api.profile().then(
  ({ preferences }) => useTheme(preferences.theme, "start"),
  () => {},
);

const applicationsLink = document.getElementById("applications-link");
function countApplications() {
  const count = marks.onBoard();
  applicationsLink.replaceChildren(
    icon("board"),
    word(`Tracker (${count})`),
    ...(count ? [h("span", { class: "count-badge", "aria-hidden": "true" }, String(count))] : []),
  );
}
function marked() {
  countApplications();
  jobBoard?.redraw?.();
}
countApplications();

const profileApi = {
  ...api,
  saveProfile: async (section, ...rest) => {
    const profile = await api.saveProfile(section, ...rest);
    if (section === "preferences") jobBoard?.preferencesSaved?.(profile.preferences);
    return profile;
  },
};

const LISTING = /^#\/listing\/(\d+)$/;
let jobBoard = null;
let jobBoardHost = null;

const SCREENS = [
  [/^#\/applications$/, "Tracker", (el) => mountApplications(el, { api, marks, onChange: marked })],
  [/^#\/saved$/, "Saved people", (el) => mountSaved(el, { api })],
  [/^#\/add$/, "Paste a job", (el) => mountPaste(el, { api, go })],
  [/^#\/profile(?:\/([a-z]+))?$/, "Profile", (el, name) => mountProfile(el, { api: profileApi, go, name })],
  [/^#\/privacy$/, "Privacy", (el) => mountPrivacy(el)],
  [/^#\/opt-out$/, "Opt out", (el) => mountOptOut(el, { api })],
];
const JOB_ROUTES = [LISTING, /^(#\/?)?$/];

const NAV = {
  Jobs: "#/",
  Listing: "#/",
  "Paste a job": "#/",
  Tracker: "#/applications",
  "Saved people": "#/saved",
  Profile: "#/profile",
  Privacy: "#/privacy",
  "Opt out": "#/privacy",
};

let screen = null;
let shown = null;
const onPhone = globalThis.matchMedia("(max-width: 56rem)");
history.scrollRestoration = "manual";

document.querySelector(".skip")?.addEventListener("click", (event) => {
  event.preventDefault();
  main.focus();
});

function isJobRoute(hash) {
  return JOB_ROUTES.some((pattern) => pattern.test(hash || "#/"));
}

function ensureJobBoard() {
  if (jobBoard) return jobBoard;
  jobBoardHost = h("div", { class: "job-board-host" });
  main.replaceChildren(jobBoardHost);
  jobBoard = mountJobBoard(jobBoardHost, {
    api,
    filters,
    marks,
    onMark: marked,
    profileApi,
    go,
  });
  return jobBoard;
}

function open() {
  if (location.hash === shown) return;
  if (location.hash && !location.hash.startsWith("#/")) {
    history.replaceState(null, "", shown || "#/");
    return;
  }
  const hash = rightAddress(location.hash, [
    ...JOB_ROUTES,
    ...SCREENS.map(([pattern]) => pattern),
  ]);
  if (hash !== location.hash) history.replaceState(null, "", hash);
  if (hash === shown) return;
  if (screen?.unsaved?.() && !confirm("Leave without saving your changes?")) {
    history.replaceState(null, "", shown || "#/");
    return;
  }
  const stayOnBoard = isJobRoute(hash) && isJobRoute(shown ?? "#/");
  if (!stayOnBoard) {
    screen?.destroy();
    screen = null;
  }
  const first = shown === null;
  const from = LISTING.exec(shown ?? "")?.[1];
  shown = hash;

  if (isJobRoute(hash)) {
    document.body.className = "at-board";
    document.title = `Jobs · Medici`;
    const board = ensureJobBoard();
    const id = LISTING.exec(hash)?.[1];
    const place = board.show(id ? Number(id) : null);
    screen = board;
    setNav("Jobs");
    window.scrollTo(0, place);
    if (!id && from && board.focusRole(Number(from))) return;
    if (!first && onPhone.matches) main.focus({ preventScroll: true });
    return;
  }

  jobBoard?.destroy();
  jobBoard = null;
  jobBoardHost = null;
  document.body.className = "at-page";
  const element = h("div", { class: "screen page-screen" });
  main.replaceChildren(element);
  const [pattern, title, mount] = SCREENS.find(([test]) => test.test(hash)) ?? SCREENS[0];
  const id = pattern.exec(hash)?.[1];
  document.title = `${title} · Medici`;
  screen = mount(element, id);
  setNav(title);
  window.scrollTo(0, 0);
  if (!first) (element.querySelector("h1") ?? main).focus({ preventScroll: true });
}

function setNav(title) {
  const href = NAV[title] ?? "#/";
  for (const tab of document.querySelectorAll(".nav-rail nav a")) {
    if (tab.getAttribute("href") === href) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  }
}

window.addEventListener("hashchange", open);
window.addEventListener("beforeunload", (event) => {
  if (screen?.unsaved?.()) event.preventDefault();
});
open();