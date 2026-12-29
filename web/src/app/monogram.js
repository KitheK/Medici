import { createApi } from "./api.js";
import { h } from "./dom.js";

const api = createApi();

/** Seconds until a logo that is being looked for is asked about again: they come one by one. */
export const RETRY_AFTER = [4, 10, 20, 40, 80];
const COLOURS = 8; // .company-logo[data-colour] in styles/logos.css

// For each listing whose logo is being looked for: how often it was asked, and when to ask again.
const missing = new Map();
const waiting = new WeakMap(); // the logos on the page still without an image: which listing each is
let watcher = null;

/** Ask for a logo when its row comes into view, and not before. */
function watch(logo, id) {
  const Watcher = globalThis.IntersectionObserver;
  if (!Watcher) return;
  watcher ??= new Watcher((rows) => {
    for (const { isIntersecting, target } of rows) {
      if (!isIntersecting) continue;
      watcher.unobserve(target);
      ask(target, waiting.get(target));
    }
  });
  waiting.set(logo, id);
  watcher.observe(logo);
}

function askLater(logo, id) {
  const { tries, at } = missing.get(id);
  if (tries > RETRY_AFTER.length) return; // drawing the row again later asks once more
  setTimeout(() => {
    if (logo.isConnected) watch(logo, id);
  }, at - Date.now());
}

/** Medici says where the logo is, or that there is none: a missing image would be an error. */
async function ask(logo, id) {
  if (missing.get(id)?.at > Date.now()) {
    askLater(logo, id);
    return;
  }
  let answer = null;
  try {
    answer = await api.logo(id);
  } catch {
    // Medici is not running: the page says so elsewhere, and the letters stay.
  }
  if (typeof answer?.logo === "string" && answer.logo.startsWith("/api/logo?")) {
    missing.delete(id);
    show(logo, answer.logo);
  } else if (answer?.looking) {
    const tries = (missing.get(id)?.tries ?? 0) + 1;
    const wait = RETRY_AFTER[Math.min(tries, RETRY_AFTER.length) - 1];
    missing.set(id, { tries, at: Date.now() + wait * 1000 });
    askLater(logo, id);
  }
}

function show(logo, src) {
  // The image joins the page only once it has loaded, so there is never a broken one.
  const image = h("img", { alt: "", onload: () => logo.append(image), src });
}

/** The same colour for the same name, on every screen and every visit. */
function colourOf(name) {
  let sum = 7;
  for (const letter of name.toLowerCase()) sum = (sum * 31 + letter.codePointAt(0)) % 100_003;
  return sum % COLOURS;
}

/**
 * A company's letters, with its logo over them once Medici has one. `id` is the listing. The logo
 * comes from Medici's own server: the browser never asks any other site. The company's name stands
 * beside it wherever it is used, so it says nothing to a screen reader.
 */
export function companyMonogram(company, { size = "sm", id = null } = {}) {
  const text = (company ?? "?").trim();
  const parts = text.split(/\s+/).filter(Boolean);
  const mono =
    parts.length >= 2
      ? `${parts[0][0] ?? ""}${parts[1][0] ?? ""}`.toUpperCase()
      : text.slice(0, 2).toUpperCase();
  const logo = h(
    "span",
    { class: `company-logo company-logo-${size}`, "data-colour": String(colourOf(text)), "aria-hidden": "true" },
    h("span", { class: "company-logo-monogram" }, mono),
  );
  if (id !== null) watch(logo, id);
  return logo;
}
