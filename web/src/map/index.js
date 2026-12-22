// Who is who for one role (E7-3): the company, then the suspected recruiter and the team members
// found for it. Plain nested lists, so it reads the same with a screen reader and needs no drawing.

import { h } from "../app/dom.js";
import { icon } from "../app/icons.js";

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
          icon("source"),
          listing?.company ?? "The company",
        ),
        h(
          "ul",
          {},
          group("Suspected recruiter", recruiters, "recruiter"),
          group(team.length === 1 ? "Team member" : "Team members", team, "people"),
        ),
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