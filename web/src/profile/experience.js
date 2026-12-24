// Jobs, internships and volunteer work, in the order they appear on the resume.

import { listPart, mountSection } from "./list.js";

export const ready = true;

export const POINTS = {
  key: "bullets",
  list: {
    label: "What you did",
    hint: "One point each. Press Enter to start the next one.",
    one: "Point",
    add: "Add a point",
    lengths: true,
    field: { rows: 2 },
  },
};

const KINDS = [
  ["", "Not chosen"],
  ["internship", "Internship"],
  ["co-op", "Co-op"],
  ["job", "Job"],
  ["volunteer", "Volunteer"],
];

const FIELDS = [
  { key: "name", label: "Employer" },
  { key: "title", label: "Your title" },
  { key: "kind", label: "Type", options: KINDS },
  { key: "location", label: "Place" },
  { key: "start", label: "Start", placeholder: "May 2026" },
  { key: "end", label: "End", placeholder: "Aug 2026", unless: "current" },
  { key: "current", label: "I work here now", type: "checkbox", wide: true },
  POINTS,
];

export const mount = (element, context) =>
  mountSection(element, context, {
    key: "experience",
    title: "Experience",
    lead: "Jobs, internships and volunteer work. Your resume lists them in this order.",
    save: "Save experience",
    build: listPart({ one: "Job", add: "Add a job", fields: FIELDS }),
  });
