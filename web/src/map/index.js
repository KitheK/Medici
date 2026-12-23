// Who is who for one role (E7-3): you, applying for the role; the company; then the suspected
// recruiter and the team members found for it. Plain nested lists, so it reads the same with a screen reader and needs no drawing.
// Every person shown here carries what their card carries: how sure Medici is, whether the
// company confirms them, the exact words they were found by, and where those words came from.

import { h, link, siteOf } from "../app/dom.js";
import { icon } from "../app/icons.js";
import { confidenceTag, confirmedTag } from "../review/card.js";

function personNode(person) {
  return h(
    "li",
    {},
    h(
      "span",
      { class: "node" },
      h("strong", {}, person.name),
      person.role_text ? h("span", { class: "muted" }, person.role_text) : null,
    ),
    h(
      "div",
      { class: "node-evidence" },
      h("p", { class: "node-tags" }, confidenceTag(person), confirmedTag(person)),
      person.excerpt ? h("blockquote", {}, person.excerpt) : null,
      link(person.source_url, [icon("external"), `Source: ${siteOf(person.source_url)}`]),
    ),
  );
}

function group(title, people, iconName) {
  if (!people.length) return null;
  return h(
    "li",
    {},
    h("span", { class: "node group with-icon" }, icon(iconName), title),
    h("ul", {}, ...people.map(personNode)),
  );
}

export function mountMindMap(element, { listing, people }) {
  const recruiters = people.filter((person) => person.label === "recruiter");
  const team = people.filter((person) => person.label !== "recruiter");
  const company = h(
    "li",
    {},
    h("span", { class: "node company with-icon" }, icon("building"), listing?.company ?? "The company"),
    h(
      "ul",
      {},
      group("Suspected recruiter", recruiters, "recruiter"),
      group(team.length === 1 ? "Team member" : "Team members", team, "people"),
    ),
  );
  element.replaceChildren(
    h(
      "ul",
      { class: "mind-map", "aria-label": "Who is who" },
      h(
        "li",
        {},
        h(
          "span",
          { class: "node root with-icon" },
          icon("facts"),
          h("strong", {}, "You"),
          listing?.title ? h("span", { class: "muted" }, `Applying for ${listing.title}`) : null,
        ),
        h("ul", {}, company),
      ),
    ),
    h(
      "p",
      { class: "mind-map-legend with-icon" },
      icon("info"),
      "From the people found above. Nobody here has been contacted.",
    ),
  );
}