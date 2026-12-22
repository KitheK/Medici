// Privacy notice and opt-out guidance (E8-2).

import { h } from "../app/dom.js";

export function mountPrivacy(element, { onClose }) {
  element.replaceChildren(
    h(
      "div",
      { class: "privacy-doc" },
      h("h1", { tabindex: "-1" }, "Privacy notice"),
      h(
        "p",
        {},
        "Medici runs on your machine. Listings, contacts, drafts and facts stay in your local database until they expire or you delete them.",
      ),
      h(
        "p",
        {},
        "Unsaved results expire after 30 days. Saved contacts go stale after 180 days without re-verification.",
      ),
      h(
        "p",
        {},
        "Opt-outs are stored as fingerprints, not raw email addresses. Use Remove on a contact card to add someone to the suppression list.",
      ),
      h(
        "p",
        {},
        "Medici never emails, messages, or connects on your behalf. Copy buttons put text on your clipboard only.",
      ),
      h(
        "button",
        { type: "button", class: "btn", onclick: onClose },
        "Back to workspace",
      ),
    ),
  );
}