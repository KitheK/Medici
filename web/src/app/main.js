// Start the page. The role list stays on the left; the address after # says what is open beside it.

import { mountApplications } from "../applications/applications.js";
import { mountPrivacy } from "../legal/privacy.js";
import { mountListings } from "../listings/listings.js";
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

function statCard(name, tone, count, label) {
  const live = name === "new" && count > 0;
  return h(
    "article",
    { class: "stat-card" },
    h("span", { class: `icon-chip tone-${tone}${live ? " stat-live" : ""}` }, icon(name)),
    h("strong", {}, String(count)),
    h("span", { class: "muted" }, label),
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

      element.replaceChildren(
        h(
          "section",
          { class: "home" },
          h("header", { class: "home-hero" }, h("p", { class: "eyebrow" }, "Workspace")),
          h("h1", { tabindex: "-1" }, "Plan outreach for each role"),
          h(
            "p",
            { class: "lead" },
            "Pick a role on the left, or jump straight to facts, applications, or a new posting.",
          ),
          h(
            "div",
            { class: "stat-grid", role: "group", "aria-label": "Live counts" },
            statCard("roles", "strong", openCount, "Open roles"),
            statCard("saved", "good", savedCount, "Saved roles"),
            statCard("board", "strong", activeCount, "Active applications"),
            statCard("new", newCount ? "warn" : "strong", newCount, "New in 2 days"),
          ),
          h(
            "div",
            { class: "quick-actions" },
            h("p", { class: "eyebrow" }, "Quick actions"),
            h(
              "div",
              { class: "actions" },
              h("a", { class: "button main", href: "#/add" }, icon("plus"), "Add a posting"),
              h("a", { class: "button", href: "#/applications" }, icon("board"), "Applications"),
              h("a", { class: "button btn-ghost", href: "#/facts" }, icon("facts"), "Your facts"),
              h("a", { class: "button btn-ghost", href: "#/privacy" }, icon("privacy"), "Privacy"),
            ),
          ),
          h(
            "section",
            { class: "welcome empty-card" },
            h("p", { class: "eyebrow with-icon" }, icon("inbox"), "How Medici helps"),
            h(
              "ol",
              { class: "steps" },
              h(
                "li",
                {},
                h("strong", { class: "with-icon" }, icon("people"), "Find the people"),
                h(
                  "span",
                  {},
                  "One likely recruiter and two team members, each with a source link and excerpt.",
                ),
              ),
              h(
                "li",
                {},
                h("strong", { class: "with-icon" }, icon("email"), "Check the addresses"),
                h("span", {}, "Every email stays labelled unverified until you confirm it worked."),
              ),
              h(
                "li",
                {},
                h("strong", { class: "with-icon" }, icon("draft"), "Write the drafts"),
                h(
                  "span",
                  {},
                  "An email and a one-page resume from your facts only. You copy them; Medici never reaches out for you.",
                ),
              ),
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
