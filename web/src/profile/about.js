// Your name and how to reach you: the top of the resume and the end of an email.

import { fieldsPart, mountSection } from "./list.js";

export const ready = true;

const FIELDS = [
  { key: "name", label: "Your name", autocomplete: "name" },
  { key: "email", label: "Email", type: "email", autocomplete: "email" },
  { key: "phone", label: "Phone", type: "tel", autocomplete: "tel" },
  { key: "city", label: "City", autocomplete: "address-level2" },
  {
    key: "links",
    list: {
      label: "Links",
      hint: "Up to three, each starting with https://.",
      one: "Link",
      add: "Add a link",
      max: 3,
      field: { type: "url" },
    },
  },
];

export const mount = (element, context) =>
  mountSection(element, context, {
    key: "about",
    title: "About you",
    lead: "This heads your resume and signs your emails. It is never sent to a model.",
    save: "Save about you",
    build: (value, tools) => fieldsPart(FIELDS, value, tools),
  });
