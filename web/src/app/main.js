// Start the page. The role list stays on the left; the address after # says what is open beside it.

import { mountApplications } from "../applications/applications.js";
import { mountPrivacy } from "../legal/privacy.js";
import { mountListings } from "../listings/listings.js";
import { mountPaste } from "../listings/paste.js";
import { mountListing } from "../review/review.js";
import { createApi } from "./api.js";
import { brand } from "./brand.js";
import { h } from "./dom.js";
import { icon } from "./icons.js";
import { mountFacts } from "./facts.js";
import { createMarks } from "./marks.js";
import { applyTheme, loadTheme, saveTheme } from "./theme.js";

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
document.querySelector(".local-chip")?.prepend(icon("lock"));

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

function welcome(element) {
  element.replaceChildren(
    h(
      "section",
      { class: "welcome" },
      h("h1", { tabindex: "-1" }, "Pick a role to start"),
      h(
        "p",
        { class: "lead" },
        "Open any role on the left. Medici then helps with three things for it.",
      ),
      h(
        "ol",
        { class: "steps" },
        h(
          "li",
          {},
          h("strong", { class: "with-icon" }, icon("people"), "Find the people"),
          h("span", {}, "A likely recruiter and two team members, each with where they were found."),
        ),
        h(
          "li",
          {},
          h("strong", { class: "with-icon" }, icon("email"), "Check the addresses"),
          h("span", {}, "Every email is a guess until you mark it as working."),
        ),
        h(
          "li",
          {},
          h("strong", { class: "with-icon" }, icon("write"), "Write the drafts"),
          h("span", {}, "An email and a one-page resume, built only from your facts. You copy them; Medici sends nothing."),
        ),
      ),
      h(
        "p",
        { class: "actions" },
        h("a", { class: "button main", href: "#/facts" }, icon("facts"), "Add your facts"),
        h("a", { class: "button", href: "#/add" }, icon("plus"), "Paste a job"),
      ),
    ),
  );
  return { destroy() {} };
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
