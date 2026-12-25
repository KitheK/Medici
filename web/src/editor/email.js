// The draft email: subject and body, saved as typed. Copy only; Medici never sends anything.

import { field, h, loading } from "../app/dom.js";
import { icon } from "../app/icons.js";
import { copyButton, problemNotice, saveStatus, warningBox } from "./parts.js";
import { createSaver } from "./saver.js";

export function emailEditor({
  listingId,
  personId,
  people,
  draft,
  api,
  copy,
  delay,
  contactsSearched = false,
}) {
  const el = h("section", { class: "draft-part", "aria-labelledby": "email-heading" });
  const nameOf = (id) => people.find((person) => person.id === id)?.name ?? null;
  const chosen = nameOf(personId);
  let saver = null;
  let copies = [];

  const heading = h("h3", { id: "email-heading" }, "Email");

  function noDraft(notice = null) {
    if (!chosen) {
      const line = contactsSearched
        ? "Nobody was found for this role, so there is no one to address yet. You can still tailor the resume below, or try Look again on the People tab."
        : "Find contacts first, then draft an email to one of them.";
      el.replaceChildren(heading, h("p", { class: "muted" }, line));
      return;
    }
    const start = h(
      "button",
      { type: "button", class: "main", onclick: () => create(false) },
      icon("write"),
      `Draft an email to ${chosen}`,
    );
    el.replaceChildren(...[heading, notice, start].filter(Boolean));
  }

  async function create(replace) {
    const waiting = loading(`Writing a first draft to ${chosen}…`);
    el.replaceChildren(heading, waiting);
    try {
      const options = replace ? { person_id: personId, replace: true } : { person_id: personId };
      const made = await api.createDraft(listingId, "email", options);
      show(made.draft);
    } catch (problem) {
      if (draft && replace) show(draft, problemNotice(problem));
      else noDraft(problemNotice(problem));
    }
  }

  function addressee(content) {
    const to = nameOf(content.person_id);
    if (!to) return h("p", { class: "muted" }, "This email was written to someone no longer listed.");
    if (!chosen || content.person_id === personId) return h("p", { class: "muted" }, `To ${to}.`);
    const box = h("div", { class: "replace" });
    const ask = () => {
      const yes = h(
        "button",
        { type: "button", class: "danger small with-icon", onclick: () => create(true) },
        icon("yes"),
        "Yes, replace it",
      );
      const keep = h(
        "button",
        { type: "button", class: "quiet small with-icon", onclick: offer },
        icon("no"),
        "Keep this one",
      );
      box.replaceChildren(
        h("p", {}, `A new draft to ${chosen} takes the place of this one and your edits to it.`),
        h("div", { class: "actions" }, yes, keep),
      );
      keep.focus();
    };
    const offer = () => {
      const swap = h(
        "button",
        { type: "button", class: "quiet small with-icon", onclick: ask },
        icon("write"),
        `Write to ${chosen} instead`,
      );
      box.replaceChildren(h("p", {}, `This email is to ${to}.`), swap);
    };
    offer();
    return box;
  }

  function stop() {
    saver?.stop();
    for (const button of copies) button.stop();
  }

  function show(current, notice = null) {
    draft = current;
    const content = { ...current.content };
    const status = saveStatus(() => saver.retry());
    const warnings = warningBox();
    stop();
    const fill = (list) => warnings.fill(list.map((warning) => warning.message));
    saver = createSaver({
      delay,
      save: async (latest, options) =>
        (await api.saveDraft(listingId, "email", latest, options)).warnings,
      show: (state, detail) => {
        status.show(state, detail);
        if (state === "saved") fill(detail);
      },
    });
    const changed = (key, input) => () => {
      content[key] = input.value;
      status.dirty();
      saver.change({ ...content });
    };
    const subject = field({ label: "Subject", value: content.subject });
    const body = field({ label: "Email", rows: 14, value: content.body });
    subject.input.addEventListener("input", changed("subject", subject.input));
    body.input.addEventListener("input", changed("body", body.input));
    body.row.append(warnings.el);
    fill(current.warnings ?? []);
    const copied = h("p", { class: "status", role: "status", "aria-live": "polite" });
    copies = [
      copyButton("Copy subject", () => subject.input.value, copy, copied),
      copyButton("Copy email", () => body.input.value, copy, copied),
    ];
    el.replaceChildren(
      ...[heading, notice].filter(Boolean),
      addressee(content),
      subject.row,
      body.row,
      h(
        "div",
        { class: "actions" },
        copies.map((button) => button.el),
      ),
      copied,
      status.el,
    );
  }

  if (draft) show(draft);
  else noDraft();
  return {
    el,
    flush: (options) => saver?.flush(options),
    unsaved: () => saver?.unsaved() ?? false,
    destroy: stop,
  };
}
