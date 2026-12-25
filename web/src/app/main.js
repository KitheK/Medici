// Start the page. The role list stays on the left; the address after # says what is open beside it.

import { mountApplications } from "../applications/applications.js";
import { mountOptOut } from "../legal/optout.js";
import { mountProfile } from "../profile/index.js";
import { mountPrivacy } from "../legal/privacy.js";
import { mountListings, spotlightListingCard } from "../listings/listings.js";
import { mountPaste } from "../listings/paste.js";
import { mountListing } from "../review/review.js";
import { mountSaved } from "../saved/saved.js";
import { rightAddress } from "./address.js";
import { createApi } from "./api.js";
import { brand } from "./brand.js";
import { failed, h, loading } from "./dom.js";
import { icon } from "./icons.js";
import { createMarks, liveCounts } from "./marks.js";
import { useTheme, watchTheme } from "./theme.js";
import { isNew } from "../listings/filter.js";

const api = createApi();
const filters = {};
const marks = createMarks();
const main = document.getElementById("main");
const go = (hash) => {
  location.hash = hash;
};

document.getElementById("brand").replaceWith(brand());

const NAV_ICONS = { "#/": "roles", "#/applications": "board", "#/saved": "people", "#/profile": "facts", "#/privacy": "privacy" };
for (const tab of document.querySelectorAll(".top nav a")) {
  tab.prepend(icon(NAV_ICONS[tab.getAttribute("href")]));
}
const localChip = document.querySelector(".local-chip");
if (localChip) localChip.prepend(icon("shield"));

let theme = null;
const themeButton = document.getElementById("theme");
watchTheme((mode) => {
  theme = mode;
  themeButton.replaceChildren(icon(mode === "dark" ? "sun" : "moon"), mode === "dark" ? "Light" : "Dark");
  themeButton.setAttribute("aria-label", mode === "dark" ? "Use light colours" : "Use dark colours");
});
themeButton.addEventListener("click", () => useTheme(theme === "dark" ? "light" : "dark", "button"));
api.profile().then(
  ({ preferences }) => useTheme(preferences.theme, "start"),
  () => {}, // The theme can wait; a screen that needs the profile says what went wrong.
);

const applicationsLink = document.getElementById("applications-link");
let refreshHome = null;
let rail;
function countApplications() {
  applicationsLink.replaceChildren(icon("board"), `Applications (${marks.onBoard()})`);
}
function marked() {
  countApplications();
  rail?.redraw();
  refreshHome?.();
}
rail = mountListings(document.getElementById("rail"), { api, filters, marks, onMark: marked, onForgotten: countApplications });
marked();

function statAction(name, tone, count, label, { live = false, onclick }) {
  return h(
    "button",
    {
      type: "button",
      class: "stat-card stat-action",
      onclick,
    },
    h("span", { class: `stat-icon tone-${tone}${live ? " stat-live" : ""}` }, icon(name)),
    h("strong", {}, String(count)),
    h("span", { class: "muted" }, label),
    h("span", { class: "stat-arrow", "aria-hidden": "true" }, icon("arrow")),
  );
}

const STEPS = [
  ["people", "Find the people", "Up to one recruiter and two team members, each with where they were found."],
  ["email", "Check addresses", "Every email guess stays labelled unverified until you mark it as working."],
  ["draft", "Write drafts", "An email and a resume from your facts. You copy them; Medici sends nothing."],
];

function welcome(element) {
  let cancelled = false;
  let listings = [];
  element.replaceChildren(loading("Loading your workspace…"));

  function draw(refocus = null) {
    const now = new Date();
    const { saved, active } = liveCounts(listings, marks);
    const newCount = listings.filter((listing) => isNew(listing, now)).length;
    const sortNewest = (a, b) =>
      Date.parse(b.posted_at ?? b.added_at) - Date.parse(a.posted_at ?? a.added_at) || b.id - a.id;
    const newest = [...listings].sort(sortNewest).slice(0, 4);
    const spotlight = newest.map((item) =>
      spotlightListingCard(item, now, {
        marks,
        onMark: (kind, id) => {
          marks.toggle(kind, id);
          marked();
          // Redraw so the card and the saved count agree, and keep focus on the same button.
          draw(id);
        },
      }),
    );

    element.replaceChildren(
      h(
        "section",
        { class: "home command-center home-grid" },
        h("header", { class: "home-hero" }, h("p", { class: "eyebrow" }, "Workspace")),
        h("h1", { tabindex: "-1" }, "Plan outreach for each role"),
        h("p", { class: "lead" }, "Use the live counts below, or open a fresh role from the spotlight."),
        h(
          "div",
          { class: "stat-grid", role: "group", "aria-label": "Live counts" },
          statAction("roles", "strong", listings.length, "Open roles", { onclick: () => rail.showAll() }),
          statAction("saved", "good", saved, "Saved roles", { onclick: () => rail.showSavedOnly() }),
          statAction("board", "strong", active, "Active applications", {
            onclick: () => go("#/applications"),
          }),
          statAction("new", "strong", newCount, "New in 2 days", {
            live: newCount > 0,
            onclick: () => rail.showPostedWithin(2),
          }),
        ),
        h(
          "section",
          { class: "spotlight", "aria-label": "New roles spotlight" },
          h(
            "div",
            { class: "section-head" },
            h("h2", { class: "with-icon" }, icon("new"), "Newest roles"),
            h("a", { href: "#/add", class: "button quiet small with-icon" }, icon("plus"), "Paste a job"),
          ),
          spotlight.length
            ? h("div", { class: "spotlight-grid" }, ...spotlight)
            : h("p", { class: "muted empty-card" }, "No open roles yet. Paste one to get started."),
        ),
        h(
          "section",
          { class: "workflow-strip", "aria-label": "How Medici works" },
          h("p", { class: "eyebrow" }, "Three steps, on each role's page"),
          h(
            "ol",
            { class: "workflow-grid" },
            ...STEPS.map(([shape, name, line]) =>
              h("li", { class: "workflow-step" }, icon(shape), h("strong", {}, name), h("span", {}, line)),
            ),
          ),
        ),
        h(
          "div",
          { class: "quick-actions" },
          h("p", { class: "eyebrow" }, "Quick links"),
          h(
            "div",
            { class: "actions" },
            h("a", { class: "button btn-ghost", href: "#/profile" }, icon("facts"), "Profile"),
            h("a", { class: "button btn-ghost", href: "#/privacy" }, icon("privacy"), "Privacy"),
          ),
        ),
      ),
    );
    if (refocus !== null) {
      const index = newest.findIndex((item) => item.id === refocus);
      element.querySelectorAll(".spotlight-card .bookmark-btn")[index]?.focus();
    }
  }

  (async () => {
    try {
      const payload = await api.listings();
      if (cancelled) return;
      listings = payload.listings ?? [];
      draw();
    } catch {
      if (!cancelled) {
        element.replaceChildren(
          failed("Medici could not load your open roles.", () => {
            welcome(element);
          }),
        );
      }
    }
  })();

  return {
    redraw: draw,
    destroy() {
      cancelled = true;
    },
  };
}

const LISTING = /^#\/listing\/(\d+)$/;

// Preferences saved on their page are used in the role list at once.
const profileApi = {
  ...api,
  saveProfile: async (section, ...rest) => {
    const profile = await api.saveProfile(section, ...rest);
    if (section === "preferences") rail.preferencesSaved(profile.preferences);
    return profile;
  },
};

const SCREENS = [
  [
    LISTING,
    "Listing",
    (el, id) =>
      mountListing(el, {
        api,
        id: Number(id),
        marks,
        onMark: marked,
        onPeople: (listing, count) => rail.setContacts(listing, count),
        loadProfile: () => api.profile(),
      }),
  ],
  [/^#\/applications$/, "Applications", (el) => mountApplications(el, { api, marks, onChange: marked })],
  [/^#\/saved$/, "Saved people", (el) => mountSaved(el, { api })],
  [/^#\/add$/, "Paste a job", (el) => mountPaste(el, { api, go })],
  [/^#\/profile(?:\/([a-z]+))?$/, "Profile", (el, name) => mountProfile(el, { api: profileApi, go, name })],
  [/^#\/privacy$/, "Privacy", (el) => mountPrivacy(el)],
  [/^#\/opt-out$/, "Opt out", (el) => mountOptOut(el, { api })],
  [/^(#\/?)?$/, "Roles", (el) => welcome(el)],
];
const NAV = {
  Roles: "#/",
  Listing: "#/",
  "Paste a job": "#/",
  Applications: "#/applications",
  "Saved people": "#/saved",
  Profile: "#/profile",
  Privacy: "#/privacy",
  "Opt out": "#/privacy",
};

let screen = null;
let shown = null;
// Where the role list was, on a phone. There the list is a screen of its own.
let listPlace = 0;
const onPhone = globalThis.matchMedia("(max-width: 56rem)");
history.scrollRestoration = "manual"; // open() below decides where each screen starts.

// The skip link moves focus to the open screen. It must not change the address: an address
// that is not a screen would open Roles in place of the role you were reading.
document.querySelector(".skip")?.addEventListener("click", (event) => {
  event.preventDefault();
  main.focus();
});

function open() {
  if (location.hash === shown) return;
  // A plain in-page anchor (for example #main) is not a screen: stay where you are.
  if (location.hash && !location.hash.startsWith("#/")) {
    history.replaceState(null, "", shown || "#/");
    return;
  }
  // An old or mistyped address is put right in place: Back must not lead to it again.
  const hash = rightAddress(location.hash, SCREENS.map(([pattern]) => pattern));
  if (hash !== location.hash) history.replaceState(null, "", hash);
  if (hash === shown) return;
  if (screen?.unsaved?.() && !confirm("Leave without saving your changes?")) {
    history.replaceState(null, "", shown || "#/");
    return;
  }
  if (document.body.className === "at-home" && shown !== null) listPlace = window.scrollY;
  const from = LISTING.exec(shown ?? "")?.[1];
  screen?.destroy();
  refreshHome = null;
  const first = shown === null;
  shown = hash;
  const element = h("div", { class: "screen" });
  main.replaceChildren(element);
  const [pattern, title, mount] = SCREENS.find(([test]) => test.test(hash)) ?? SCREENS.at(-1);
  const id = pattern.exec(hash)?.[1];
  document.title = `${title} · Medici`;
  document.body.className = title === "Roles" ? "at-home" : "at-page";
  rail.select(title === "Listing" ? Number(id) : null);
  screen = mount(element, id);
  if (title === "Roles" && screen?.redraw) refreshHome = screen.redraw;
  for (const tab of document.querySelectorAll(".top nav a")) {
    if (tab.getAttribute("href") === NAV[title]) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  }
  const backToList = title === "Roles" && onPhone.matches;
  window.scrollTo(0, backToList ? listPlace : 0);
  if (backToList && from && rail.focusRole(Number(from))) return;
  if (!first) (element.querySelector("h1") ?? main).focus({ preventScroll: true });
}

window.addEventListener("hashchange", open);
window.addEventListener("beforeunload", (event) => {
  if (screen?.unsaved?.()) event.preventDefault();
});
open();
