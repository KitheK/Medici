// Start the page and switch screens. The address after # says which screen is open.

import { mountListings } from "../listings/listings.js";
import { mountPaste } from "../listings/paste.js";
import { mountListing } from "../review/review.js";
import { createApi } from "./api.js";
import { h } from "./dom.js";
import { mountFacts } from "./facts.js";

const api = createApi();
const filters = {};
const main = document.getElementById("main");
const go = (hash) => {
  location.hash = hash;
};

const SCREENS = [
  [/^#\/listing\/(\d+)$/, "Listing", (el, id) => mountListing(el, { api, id: Number(id) })],
  [/^#\/add$/, "Paste a job", (el) => mountPaste(el, { api, go })],
  [/^#\/facts$/, "Your facts", (el) => mountFacts(el, { api })],
  [/^(#\/?)?$/, "Listings", (el) => mountListings(el, { api, filters })],
];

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
  document.title = `${title} · Medici`;
  screen = mount(element, pattern.exec(hash)?.[1]);
  for (const tab of document.querySelectorAll("nav a")) {
    const current = tab.getAttribute("href") === (title === "Your facts" ? "#/facts" : "#/");
    if (current) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  }
  window.scrollTo(0, 0);
  if (!first) (element.querySelector("h1") ?? main).focus({ preventScroll: true });
}

window.addEventListener("hashchange", open);
window.addEventListener("beforeunload", (event) => {
  if (screen?.unsaved?.()) event.preventDefault();
});
open();
