// Mind map hook (E7-3): you, company, recruiter, team — from API payload only.

import { h } from "../app/dom.js";

export function mountMindMap(element, { listing, people, userName = "You" }) {
  const recruiter = people.find((person) => person.label === "recruiter");
  const team = people.filter((person) => person.label !== "recruiter");
  const company = listing?.company ?? "Company";

  const nodes = [
    { id: "you", label: userName, x: 40, y: 120 },
    { id: "company", label: company, x: 200, y: 40 },
    { id: "recruiter", label: recruiter?.name ?? "Recruiter", x: 200, y: 120 },
    ...team.map((person, index) => ({
      id: `team-${person.id}`,
      label: person.name,
      x: 200,
      y: 170 + index * 46,
    })),
  ];

  const edges = [
    ["you", "company"],
    ["you", "recruiter"],
    ...team.map((person) => ["you", `team-${person.id}`]),
    ...team.map((person) => ["company", `team-${person.id}`]),
  ];

  const byId = Object.fromEntries(nodes.map((node) => [node.id, node]));

  const svgParts = [];
  for (const [from, to] of edges) {
    const a = byId[from];
    const b = byId[to];
    if (!a || !b) continue;
    svgParts.push(
      h("line", {
        x1: String(a.x + 50),
        y1: String(a.y + 12),
        x2: String(b.x),
        y2: String(b.y + 12),
        stroke: "currentColor",
        "stroke-opacity": "0.25",
      }),
    );
  }
  for (const node of nodes) {
    svgParts.push(
      h(
        "g",
        {},
        h("rect", {
          x: String(node.x),
          y: String(node.y),
          width: "120",
          height: "28",
          rx: "8",
          fill: "var(--surface-2)",
          stroke: "var(--border)",
        }),
        h(
          "text",
          {
            x: String(node.x + 8),
            y: String(node.y + 18),
            fill: "currentColor",
            "font-size": "11",
          },
          node.label.length > 14 ? `${node.label.slice(0, 13)}…` : node.label,
        ),
      ),
    );
  }

  element.replaceChildren(
    h("div", { class: "mind-map", "aria-label": "Outreach map" }, h("svg", { viewBox: "0 0 340 280" }, ...svgParts)),
    h(
      "div",
      { class: "mind-map-legend" },
      h("span", {}, "Saved locally — lines show who you might reach for this role."),
    ),
  );
}