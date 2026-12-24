// Schools, in the order they appear on the resume.

import { byLine, listPart, mountSection } from "./list.js";

export const ready = true;

const FIELDS = [
  { key: "name", label: "School" },
  { key: "degree", label: "Degree" },
  { key: "location", label: "Place", wide: true },
  { key: "start", label: "Start", placeholder: "Sep 2023" },
  { key: "end", label: "End", placeholder: "Apr 2027" },
  { key: "expected", label: "The end date is expected", type: "checkbox", wide: true },
  { key: "awards", label: "Awards", ...byLine },
  { key: "courses", label: "Relevant courses", ...byLine },
];

export const mount = (element, context) =>
  mountSection(element, context, {
    key: "education",
    title: "Education",
    lead: "Your resume lists schools in this order.",
    save: "Save education",
    build: listPart({ one: "School", add: "Add a school", fields: FIELDS }),
  });
