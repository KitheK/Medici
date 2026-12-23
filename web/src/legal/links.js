// The privacy notice and the opt-out page, linked from the foot of the review screen (E8-2).

import { h } from "../app/dom.js";
import { icon } from "../app/icons.js";

export const DRAFT_LABEL = "Draft — awaiting legal review (E0-2)";

export function legalFooter() {
  return h(
    "footer",
    { class: "actions legal-links", "aria-label": "Privacy" },
    h("a", { class: "button btn-ghost", href: "#/privacy" }, icon("privacy"), "Privacy notice"),
    h("a", { class: "button btn-ghost", href: "#/opt-out" }, icon("remove"), "Opt out"),
  );
}

/** The plain mark that the wording is not final until the legal read (E0-2). */
export const draftNote = () =>
  h("p", { class: "notice with-icon", role: "note" }, icon("caution"), DRAFT_LABEL);
