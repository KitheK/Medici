// What Medici keeps, for how long, and how to remove someone (E8-2).

import { h } from "../app/dom.js";

export function mountPrivacy(element) {
  element.replaceChildren(
    h(
      "article",
      { class: "prose-page" },
      h("h1", { tabindex: "-1" }, "Privacy"),
      h(
        "p",
        { class: "lead" },
        "Medici runs on this computer. What it finds stays in its own database here.",
      ),
      h("h2", {}, "What is kept, and for how long"),
      h(
        "ul",
        {},
        h(
          "li",
          {},
          "Each listing is deleted 14 days after Medici adds it, with the people found for it and its drafts.",
        ),
        h("li", {}, "Your facts stay until you change or remove them on the Your facts page."),
        h(
          "li",
          {},
          "This browser keeps your light or dark choice, the time of your last visit, and which listings you saved and how far each application got. Those marks hold listing numbers only and go when their listing does.",
        ),
      ),
      h("h2", {}, "Removing someone"),
      h(
        "p",
        {},
        "Use Remove this person on their card. They are removed from every listing, with any email drafted to them, and Medici will not suggest them again.",
      ),
      h("h2", {}, "What Medici never does"),
      h(
        "p",
        {},
        "It never sends an email, a message or a connection request for you. Copy buttons put text on your clipboard, and nothing else.",
      ),
      h("p", {}, h("a", { href: "#/" }, "Back to roles")),
    ),
  );
  return { destroy() {} };
}
