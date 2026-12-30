// Build page elements. Text always arrives as text: there is no way to pass HTML in.

const PROPERTIES = new Set(["value", "checked", "disabled", "hidden"]);
// Drawing elements must be made in the SVG namespace, or the browser treats them as unknown HTML.
const SVG_TAGS = new Set(["svg", "g", "path", "circle", "rect", "line", "polyline"]);
const SVG_NS = "http://www.w3.org/2000/svg";
const missing = (value) => value === null || value === undefined || value === false;

export function h(tag, props = {}, ...children) {
  const el = SVG_TAGS.has(tag) ? document.createElementNS(SVG_NS, tag) : document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (missing(value)) continue;
    if (typeof value === "function") el.addEventListener(name.replace(/^on/, ""), value);
    else if (PROPERTIES.has(name)) el[name] = value;
    else el.setAttribute(name, value === true ? "" : value);
  }
  el.append(...children.flat().filter((child) => !missing(child)));
  return el;
}

const isWebAddress = (value) =>
  typeof value === "string" && /^https?:\/\//i.test(value) && URL.canParse(value);

/** A link that leaves Medici, or null when the address is not an ordinary web address. */
export function link(address, label, props = {}) {
  if (!isWebAddress(address)) return null;
  return h(
    "a",
    { href: address, target: "_blank", rel: "noopener noreferrer", class: "outside", ...props },
    label,
  );
}

export const siteOf = (address) =>
  isWebAddress(address) ? new URL(address).hostname.replace(/^www\./, "") : "";

let lastId = 0;

/** A labelled input. Returns its row, the input, and a way to show what is wrong with it. */
/** The word beside an icon. A phone shows the icon alone, and a screen reader still reads this. */
export const word = (text) => h("span", { class: "word" }, text);

export function field({ label, type = "text", rows = 0, options, hint, value, ...props }) {
  lastId += 1;
  const id = `field-${lastId}`;
  const check = type === "checkbox";
  const error = h("p", { class: "field-error", id: `${id}-error`, hidden: true });
  const tag = options ? "select" : rows ? "textarea" : "input";
  const input = h(
    tag,
    {
      id,
      type: tag === "input" ? type : null,
      rows: rows || null,
      "aria-describedby": hint ? `${id}-hint ${id}-error` : `${id}-error`,
      ...props,
    },
    (options ?? []).map(([key, text]) => h("option", { value: key }, text)),
  );
  if (!check) input.value = value ?? "";
  const name = h("label", { for: id }, label);
  const row = h(
    "div",
    { class: check ? "field check" : "field" },
    check ? [input, name] : [name, input],
    hint ? h("p", { class: "hint", id: `${id}-hint` }, hint) : null,
    error,
  );
  const setError = (message) => {
    error.textContent = message ?? "";
    error.hidden = !message;
    if (message) input.setAttribute("aria-invalid", "true");
    else input.removeAttribute("aria-invalid");
  };
  return { row, input, setError };
}

export const loading = (text) => h("p", { class: "loading", role: "status" }, text);

export function failed(message, retry) {
  return h(
    "div",
    { class: "notice problem", role: "alert" },
    h("p", {}, message),
    retry ? h("button", { type: "button", class: "quiet", onclick: retry }, "Try again") : null,
  );
}

export const plural = (count, one, many = `${one}s`) => `${count} ${count === 1 ? one : many}`;

export const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
