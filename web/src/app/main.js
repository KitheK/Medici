// Start the page. The role list stays on the left; the address after # says what is open beside it.

import { mountApplications } from "../applications/applications.js";
import { mountPrivacy } from "../legal/privacy.js";
import { mountListings, spotlightListingCard } from "../listings/listings.js";
import { mountPaste } from "../listings/paste.js";
import { mountListing } from "../review/review.js";
import { createApi } from "./api.js";
import { brand } from "./brand.js";
import { failed, h, loading } from "./dom.js";
import { icon } from "./icons.js";
import { mountFacts } from "./facts.js";
import { createMarks } from "./marks.js";
import { applyTheme, loadTheme, saveTheme } from "./theme.js";
import { isNew } from "../listings/filter.js";

const api = createApi();
const filters = {};
const marks = createMarks();
const main = document.getElementById("main");
const go = (hash) => {
  location.hash = hash;
};

document.getElementById("brand").replaceWith(brand());

const NAV_ICONS = { "#/": "roles", "#/applications": "board", "#/facts": "facts", "#/privacy": "privacy" };
for (const tab of document.querySelectorAll("nav a")) {
  tab.prepend(icon(NAV_ICONS[tab.getAttribute("href")]));
}
const localChip = document.querySelector(".local-chip");
if (localChip) localChip.prepend(icon("shield"));

let theme = loadTheme();
const themeButton = document.getElementById("theme");
function showTheme() {
  applyTheme(theme);
  themeButton.replaceChildren(icon(theme === "dark" ? "sun" : "moon"), theme === "dark" ? "Light" : "Dark");
  themeButton.setAttribute("aria-label", theme === "dark" ? "Use light colours" : "Use dark colours");
}
themeButton.addEventListener("click", () => {
  theme = theme === "dark" ? "light" : "dark";
  saveTheme(theme);
  showTheme();
});
showTheme();

const rail = mountListings(document.getElementById("rail"), { api, filters, marks });
const applicationsLink = document.getElementById("applications-link");
function marked() {
  applicationsLink.replaceChildren(icon("board"), `Applications (${marks.count("applied")})`);
  rail.redraw();
}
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

function welcome(element) {
  let cancelled = false;
  element.replaceChildren(loading("Loading your workspace…"));

  (async () => {
    try {
      const payload = await api.listings();
      if (cancelled) return;
      const listings = payload.listings ?? [];
      const now = new Date();
      const openCount = listings.length;
      const savedCount = marks.count("saved");
      const activeCount = marks.count("applied");
      const newCount = listings.filter((listing) => isNew(listing, now)).length;

      const sortNewest = (a, b) =>
        Date.parse(b.posted_at ?? b.added_at) - Date.parse(a.posted_at ?? a.added_at) || b.id - a.id;
      const spotlight = [...listings].sort(sortNewest).slice(0, 4).map((item) =>
        spotlightListingCard(item, now, {
          marks,
          onMark: (kind, id) => {
            marks.toggle(kind, id);
            marked();
          },
        }),
      );

      element.replaceChildren(
        h(
          "section",
          { class: "home command-center home-grid" },
          h("header", { class: "home-hero" }, h("p", { class: "eyebrow" }, "Workspace")),
          h("h1", { tabindex: "-1" }, "Plan outreach for each role"),
          h(
            "p",
            { class: "lead" },
            "Use the live counts below, or open a fresh role from the spotlight.",
          ),
          h(
            "div",
            { class: "stat-grid", role: "group", "aria-label": "Live counts" },
            statAction("roles", "strong", openCount, "Open roles", { onclick: () => rail.showAll() }),
            statAction("saved", "good", savedCount, "Saved roles", {
              onclick: () => rail.showSavedOnly(),
            }),
            statAction("board", "strong", activeCount, "Active applications", {
              onclick: () => go("#/applications"),
            }),
            statAction("new", newCount ? "warn" : "strong", newCount, "New in 2 days", {
              live: newCount > 0,
              onclick: () => rail.showPostedWithin(2),
            }),
          ),
          h(
            "section",
            { class: "spotlight", "aria-label": "New roles spotlight" },
            h("div", { class: "section-head" }, h("h2", { class: "with-icon" }, icon("new"), "Newest roles"), h(
              "a",
              { href: "#/add", class: "button quiet small with-icon" },
              icon("plus"),
              "Paste a job",
            )),
            spotlight.length
              ? h("div", { class: "spotlight-grid" }, ...spotlight)
              : h("p", { class: "muted empty-card" }, "No open roles yet. Paste one to get started."),
          ),
          h(
            "section",
            { class: "workflow-strip", "aria-label": "How Medici works" },
            h("p", { class: "eyebrow" }, "Three steps"),
            h(
              "div",
              { class: "workflow-grid" },
              h(
                "button",
                { type: "button", class: "workflow-step", onclick: () => rail.focusList() },
                icon("people"),
                h("strong", {}, "Find the people"),
                h("span", {}, "One recruiter and two teammates with sources."),
              ),
              h(
                "button",
                { type: "button", class: "workflow-step", onclick: () => go("#/facts") },
                icon("email"),
                h("strong", {}, "Check addresses"),
                h("span", {}, "Every guess stays labelled unverified."),
              ),
              h(
                "button",
                { type: "button", class: "workflow-step", onclick: () => go("#/add") },
                icon("draft"),
                h("strong", {}, "Write drafts"),
                h("span", {}, "Copy only — Medici never reaches out."),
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
              h("a", { class: "button btn-ghost", href: "#/facts" }, icon("facts"), "Your facts"),
              h("a", { class: "button btn-ghost", href: "#/privacy" }, icon("privacy"), "Privacy"),
            ),
          ),
        ),
      );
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
    destroy() {
      cancelled = true;
    },
  };
}

const SCREENS = [
  [
    /^#\/listing\/(\d+)$/,
    "Listing",
    (el, id) =>
      mountListing(el, {
        api,
        id: Number(id),
        marks,
        onMark: marked,
        loadFacts: async () => (await api.facts()).facts,
      }),
  ],
  [/^#\/applications$/, "Applications", (el) => mountApplications(el, { api, marks, onChange: marked })],
  [/^#\/add$/, "Paste a job", (el) => mountPaste(el, { api, go })],
  [/^#\/facts$/, "Your facts", (el) => mountFacts(el, { api })],
  [/^#\/privacy$/, "Privacy", (el) => mountPrivacy(el)],
  [/^(#\/?)?$/, "Roles", (el) => welcome(el)],
];
const NAV = {
  Roles: "#/",
  Listing: "#/",
  "Paste a job": "#/",
  Applications: "#/applications",
  "Your facts": "#/facts",
  Privacy: "#/privacy",
};

let screen = null;
let shown = null;

function open() {
  const { hash } = location;
  if (hash === shown) return;
  if (screen?.unsaved?.() && !confirm("Leave without saving your changes?")) {
    history.replaceState(null, "", shown || "#/");
    return;
  }
  screen?.destroy();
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
  for (const tab of document.querySelectorAll("nav a")) {
    if (tab.getAttribute("href") === NAV[title]) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  }
  main.scrollTo?.(0, 0);
  window.scrollTo(0, 0);
  if (!first) (element.querySelector("h1") ?? main).focus({ preventScroll: true });
}

window.addEventListener("hashchange", open);
window.addEventListener("beforeunload", (event) => {
  if (screen?.unsaved?.()) event.preventDefault();
});
open();
