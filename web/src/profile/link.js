// Where in the profile to fix what a request was refused for.

import { h } from "../app/dom.js";

const WHERE = {
  facts_needed: ["#/profile", "Open your profile"],
  key_needed: ["#/profile/keys", "Open Keys"],
  model_not_set_up: ["#/profile/keys", "Open Keys"],
  not_set_up: ["#/profile/keys", "Open Keys"],
};

/** A link for a problem the profile can fix, or null. */
export function toProfile({ code }) {
  if (!Object.hasOwn(WHERE, code ?? "")) return null;
  const [href, words] = WHERE[code];
  return h("p", {}, h("a", { href }, words));
}
