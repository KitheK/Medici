// Record that someone asked not to be suggested or contacted (E8-2).
// Served by POST /api/opt-out, which keeps only keyed hashes of what is entered here.

import { field, h } from "../app/dom.js";
import { icon } from "../app/icons.js";
import { draftNote } from "./links.js";

const WHO_NEEDED = "Enter their email, profile link or name.";

export function mountOptOut(element, { api }) {
  const fields = {
    identifier: field({
      label: "Their email, profile link or name",
      autocomplete: "off",
      hint: "An email or profile link works alone. A name also needs the company.",
    }),
    company: field({ label: "Company", autocomplete: "off", hint: "Needed with a name." }),
  };
  const status = h("p", { class: "status", role: "status" });
  const record = h(
    "button",
    { type: "submit", class: "main", onclick: submit },
    "Record the opt-out",
  );

  async function submit(event) {
    event.preventDefault();
    for (const { setError } of Object.values(fields)) setError(null);
    const identifier = fields.identifier.input.value.trim();
    const company = fields.company.input.value.trim();
    if (!identifier) {
      fields.identifier.setError(WHO_NEEDED);
      fields.identifier.input.focus();
      status.textContent = "";
      return;
    }
    record.disabled = true;
    status.textContent = "Recording…";
    try {
      await api.recordOptOut(identifier, company);
      for (const { input } of Object.values(fields)) input.value = "";
      // The confirmation never repeats who it was.
      status.textContent =
        "Recorded. Medici will not suggest this person again, and has removed them from every listing.";
    } catch (problem) {
      const wrong = Object.keys(fields).filter((name) => problem.fields?.[name]);
      // A field's own message says it; the status line would only repeat it.
      status.textContent = wrong.length ? "" : problem.message;
      for (const name of wrong) fields[name].setError(problem.fields[name]);
      if (wrong.length) fields[wrong[0]].input.focus();
    } finally {
      record.disabled = false;
    }
  }

  element.replaceChildren(
    h(
      "article",
      { class: "prose-page" },
      h("p", { class: "eyebrow with-icon" }, icon("privacy"), "Trust"),
      h("h1", { tabindex: "-1" }, "Opt out"),
      draftNote(),
      h(
        "p",
        { class: "lead" },
        "If someone asks not to be contacted, record it here. They are removed from every listing, with any email drafted to them, and Medici will not suggest them again.",
      ),
      h(
        "p",
        { class: "with-icon" },
        icon("lock"),
        "Medici keeps only a keyed hash of what you enter, not the email, link or name itself. The hash is enough to recognise the person later and cannot be read back.",
      ),
      h(
        "form",
        { class: "narrow", novalidate: true, onsubmit: (event) => event.preventDefault() },
        Object.values(fields).map(({ row }) => row),
        h("div", { class: "save-bar" }, record, status),
      ),
      h(
        "p",
        {},
        "To remove someone shown on a role, you can also use Remove this person on their card.",
      ),
      h("p", {}, h("a", { href: "#/privacy", class: "with-icon" }, icon("back"), "Privacy notice")),
    ),
  );
  return {
    unsaved: () =>
      Object.values(fields).some(({ input }) => input.value.trim()) && element.isConnected,
    destroy() {},
  };
}
