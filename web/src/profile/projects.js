// Projects, in the order they appear on the resume.

import { POINTS } from "./experience.js";
import { byComma, listPart, mountSection } from "./list.js";

export const ready = true;

const FIELDS = [
  { key: "name", label: "Project" },
  { key: "link", label: "Link", type: "url", hint: "Starting with https://. Shown on your resume only." },
  { key: "start", label: "Start", placeholder: "Jan 2026" },
  { key: "end", label: "End", placeholder: "Mar 2026" },
  { key: "tools", label: "Tools used", ...byComma },
  POINTS,
];

export const mount = (element, context) =>
  mountSection(element, context, {
    key: "projects",
    title: "Projects",
    lead: "Your resume lists projects in this order.",
    save: "Save projects",
    build: listPart({ one: "Project", add: "Add a project", fields: FIELDS }),
  });
