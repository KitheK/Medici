// A ring or bar that shows a count out of a total. The fill is picked by a data-step class from
// 0 to 20, because the page's security policy allows no inline styles.

import { h } from "./dom.js";

const step = (value, total) =>
  total > 0 ? Math.round((Math.min(Math.max(value, 0), total) / total) * 20) : 0;

/** A small ring with `text` in the middle, read out as `label`. */
export function ring(value, total, { text = String(value), label, tone = "accent", size = "sm" } = {}) {
  return h(
    "span",
    {
      class: `ring ring-${size} tone-${tone}`,
      "data-step": String(step(value, total)),
      role: "img",
      "aria-label": label ?? `${value} of ${total}`,
    },
    h("span", { "aria-hidden": "true" }, text),
  );
}

/** A labelled bar: "Skills in the posting you have   3 of 5". */
export function bar(name, value, total, { tone = "accent" } = {}) {
  return h(
    "div",
    { class: "bar-row" },
    h("span", { class: "bar-name" }, name),
    h(
      "span",
      { class: `bar tone-${tone}`, "data-step": String(step(value, total)), "aria-hidden": "true" },
      h("span", {}),
    ),
    h("span", { class: "bar-value" }, `${value} of ${total}`),
  );
}
