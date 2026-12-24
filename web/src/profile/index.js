// The profile: one section at a time, each in its own file.

import { mountFacts } from "../app/facts.js";
import { h } from "../app/dom.js";
import * as data from "./data.js";
import * as keys from "./keys.js";
import * as preferences from "./preferences.js";

/** A section shows in the menu once its file says `ready`. `mount` returns `{ unsaved, destroy }`. */
const SECTIONS = [
  { key: "facts", title: "Your facts", ready: true, mount: mountFacts },
  { key: "preferences", title: "Preferences", ...preferences },
  { key: "keys", title: "Keys", ...keys },
  { key: "data", title: "Your data", ...data },
];

export function mountProfile(element, { api, go, name, sections = SECTIONS }) {
  const ready = sections.filter((section) => section.ready);
  const open = ready.find((section) => section.key === name) ?? ready[0];
  const body = h("div", { class: "screen" });
  const menu = h(
    "nav",
    { "aria-label": "Profile" },
    ready.map(({ key, title }) =>
      h("a", { href: `#/profile/${key}`, "aria-current": key === open.key ? "page" : null }, title),
    ),
  );
  element.replaceChildren(...(ready.length > 1 ? [menu, body] : [body]));
  const screen = open.mount(body, { api, go });
  return {
    unsaved: () => Boolean(screen?.unsaved?.()),
    destroy: () => screen?.destroy?.(),
  };
}
