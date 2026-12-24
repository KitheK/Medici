// The profile: one section at a time, each in its own file.

import { h } from "../app/dom.js";
import { icon } from "../app/icons.js";
import * as about from "./about.js";
import * as data from "./data.js";
import * as education from "./education.js";
import * as experience from "./experience.js";
import * as resume from "./import.js";
import * as keys from "./keys.js";
import * as overview from "./overview.js";
import * as preferences from "./preferences.js";
import * as projects from "./projects.js";
import * as skills from "./skills.js";

/** A section shows in the menu once its file says `ready`. `mount` returns `{ unsaved, destroy }`. */
const SECTIONS = [
  { key: "overview", title: "Overview", ...overview },
  { key: "about", title: "About you", ...about },
  { key: "education", title: "Education", ...education },
  { key: "experience", title: "Experience", ...experience },
  { key: "projects", title: "Projects", ...projects },
  { key: "skills", title: "Skills", ...skills },
  { key: "import", title: "Fill from a resume", ...resume },
  { key: "preferences", title: "Preferences", ...preferences },
  { key: "keys", title: "Keys", ...keys },
  { key: "data", title: "Your data", ...data },
];

// The field a link on the overview asked for, kept until the section it is in has opened.
let wanted = null;

/** A column beside the section, and on a phone a button that opens the same links below it. */
function menuOf(ready, open) {
  const toggle = h(
    "button",
    { type: "button", class: "quiet", "aria-expanded": "false", "aria-controls": "profile-links" },
    h("span", { class: "muted" }, "Section:"),
    open.title,
    icon("chevronDown"),
  );
  let shown = false;
  const show = (on) => {
    shown = on;
    menu.classList.toggle("is-open", on);
    toggle.setAttribute("aria-expanded", String(on));
  };
  const menu = h(
    "nav",
    {
      class: "profile-menu",
      "aria-label": "Profile",
      onkeydown: (event) => {
        if (event.key !== "Escape" || !shown) return;
        show(false);
        toggle.focus();
      },
    },
    toggle,
    h(
      "div",
      { class: "profile-links", id: "profile-links" },
      ready.map(({ key, title }) =>
        h(
          "a",
          {
            href: `#/profile/${key}`,
            "aria-current": key === open.key ? "page" : null,
            onclick: () => show(false),
          },
          title,
        ),
      ),
    ),
  );
  toggle.addEventListener("click", () => show(!shown));
  return menu;
}

export function mountProfile(element, { api, go, name, sections = SECTIONS }) {
  const ready = sections.filter((section) => section.ready);
  const open = ready.find((section) => section.key === name) ?? ready[0];
  const field = wanted?.section === open.key ? wanted.field : undefined;
  wanted = null;
  const body = h("div", { class: "screen" });
  element.replaceChildren(
    ready.length > 1 ? h("div", { class: "profile-layout" }, menuOf(ready, open), body) : body,
  );
  const screen = open.mount(body, {
    api,
    go,
    field,
    sections: ready.map(({ key }) => key),
    jump: (target) => {
      wanted = target;
    },
  });
  return {
    unsaved: () => Boolean(screen?.unsaved?.()),
    destroy: () => screen?.destroy?.(),
  };
}
