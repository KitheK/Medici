import { h, link } from "./dom.js";

/** Seconds until a missing logo is asked for again: Medici fetches them one by one. */
export const RETRY_AFTER = [4, 10, 20, 40, 80];

// For each listing without a logo so far: how often it was asked for, and when to ask again.
const missing = new Map();

/** The credit Logo.dev asks for. It shows from the first logo on. */
function showCredit() {
  const credit = document.getElementById("logo-credit");
  if (!credit?.hidden) return;
  credit.replaceChildren(link("https://logo.dev", "Logos provided by Logo.dev"));
  credit.hidden = false;
}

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

function ask(logo, id) {
  if (missing.get(id)?.at > Date.now()) {
    askLater(logo, id);
    return;
  }
  const image = h("img", {
    alt: "",
    // The image joins the page only once it has loaded, so there is never a broken one.
    onload: () => {
      missing.delete(id);
      logo.append(image);
      showCredit();
    },
    onerror: () => {
      const tries = (missing.get(id)?.tries ?? 0) + 1;
      const wait = RETRY_AFTER[Math.min(tries, RETRY_AFTER.length) - 1];
      missing.set(id, { tries, at: Date.now() + wait * 1000 });
      askLater(logo, id);
    },
    src: `/api/logos/${id}`,
  });
}

/**
 * A company's letters, with its logo over them once Medici has one. `id` is the listing. The logo
 * comes from Medici's own server: the browser never asks any other site.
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
    { class: `company-logo company-logo-${size}`, "aria-hidden": "true" },
    h("span", { class: "company-logo-monogram" }, mono),
  );
  if (id !== null) watch(logo, id);
  return logo;
}
