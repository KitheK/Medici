// Links into the profile: to a field, and to where to fix what a request was refused for.

import { h } from "../app/dom.js";

const KEYS = ["#/profile/keys", "Open Keys"];
const WHERE = {
  facts_needed: ["#/profile", "Open your profile"],
  key_needed: KEYS,
  model_not_set_up: KEYS,
  not_set_up: KEYS,
  no_web_search: KEYS,
};

// The field a link asked for, kept until the section it is in has opened.
let wanted = null;

/** `target` is { section, field }. */
export function jumpTo(target) {
  wanted = target;
}

/** The field asked for in this section, once. */
export function takeTarget(section) {
  const field = wanted?.section === section ? wanted.field : undefined;
  wanted = null;
  return field;
}

/** A link for a problem the profile can fix, or null. It leads to the first key that is missing. */
export function toProfile({ code, fields }) {
  if (!Object.hasOwn(WHERE, code ?? "")) return null;
  const [href, words] = WHERE[code];
  const field = code === "no_web_search" ? "search" : Object.keys(fields ?? {})[0];
  const onclick = (event) => {
    // A link opened in a new tab must not move the focus in this one.
    if (event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (href === KEYS[0] && field) jumpTo({ section: "keys", field });
  };
  return h("p", {}, h("a", { href, onclick }, words));
}
