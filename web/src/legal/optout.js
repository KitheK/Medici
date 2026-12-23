// Record that someone asked not to be suggested or contacted (E8-2).
// Served by POST /api/opt-out, which keeps only keyed hashes of what is entered here. Name and
// company are required: they are what research checks before it suggests anyone.

import { field, h } from "../app/dom.js";
import { icon } from "../app/icons.js";
import { draftNote } from "./links.js";

const NEEDED = { name: "Enter their name.", company: "Enter the company, as the role lists it." };

export function mountOptOut(element, { api }) {
  const fields = {
    name: field({ label: "Their name", autocomplete: "off" }),
    company: field({
      label: "Company",
      autocomplete: "off",
      hint: "As the role lists it, so Medici can match it.",
    }),
    email: field({
      label: "Their email",
      type: "email",
      autocomplete: "off",
      hint: "Optional. It also catches a later guess at their address.",
    }),
  };
  const status = h("p", { class: "status", role: "status" });
  const record = h(
    "button",
    { type: "submit", class: "main", onclick: submit },
    "Record the opt-out",
  );
  const read = (name) => fields[name].input.value.trim();

  async function submit(event) {
    event.preventDefault();
    for (const { setError } of Object.values(fields)) setError(null);
    status.textContent = "";
    const missing = Object.keys(NEEDED).filter((name) => !read(name));
    if (missing.length) {
      for (const name of missing) fields[name].setError(NEEDED[name]);
      fields[missing[0]].input.focus();
      return;
    }
    record.disabled = true;
    status.textContent = "Recording…";
    try {
      await api.recordOptOut({ name: read("name"), company: read("company"), email: read("email") });
      for (const { input } of Object.values(fields)) input.value = "";
      // The confirmation never repeats who it was.
      status.textContent =
        "Recorded. Medici will not suggest this person again, and removed any matching entries from your listings.";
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
        "Medici keeps only a keyed hash of what you enter, not the name, company or email itself. The hash is enough to recognise the person later and cannot be read back.",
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
    unsaved: () => Object.keys(fields).some((name) => read(name)) && element.isConnected,
    destroy() {},
  };
}
