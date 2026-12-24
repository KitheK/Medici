// Tools and languages in groups, certificates, and spoken languages.

import { byComma, byLine, fieldsPart, mountSection } from "./list.js";

export const ready = true;

const FIELDS = [
  { key: "languages", label: "Programming languages", ...byComma },
  { key: "frameworks", label: "Frameworks and libraries", ...byComma },
  { key: "tools", label: "Tools", ...byComma },
  { key: "other", label: "Other skills", ...byComma },
  { key: "certificates", label: "Certificates", ...byLine },
  { key: "spoken", label: "Spoken languages", ...byComma },
];

export const mount = (element, context) =>
  mountSection(element, context, {
    key: "skills",
    title: "Skills",
    lead: "Medici compares these with each posting. Your resume keeps the order you type.",
    save: "Save skills",
    build: (value, tools) => fieldsPart(FIELDS, value, tools),
  });
