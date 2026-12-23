// The user's own employers, schools, projects and tools. Drafts are built only from these.

import { failed, field, h, loading } from "./dom.js";

const split = (text, separator) =>
  text
    .split(separator)
    .map((part) => part.trim())
    .filter(Boolean);
const lines = (text) => split(text, "\n");
const names = (text) => split(text, /[\n,]/);

const DATES = [
  { key: "start", label: "Start", placeholder: "May 2025" },
  { key: "end", label: "End", placeholder: "Aug 2025" },
];
const DID = {
  key: "bullets",
  label: "What you did",
  rows: 4,
  hint: "One point per line.",
  read: lines,
  join: "\n",
};
const SECTIONS = [
  {
    key: "employers",
    title: "Employers",
    add: "Add an employer",
    fields: [
      { key: "name", label: "Employer" },
      { key: "title", label: "Your title" },
      { key: "location", label: "Place" },
      ...DATES,
      DID,
    ],
  },
  {
    key: "schools",
    title: "Schools",
    add: "Add a school",
    fields: [
      { key: "name", label: "School" },
      { key: "degree", label: "Degree" },
      { key: "location", label: "Place" },
      ...DATES,
    ],
  },
  {
    key: "projects",
    title: "Projects",
    add: "Add a project",
    fields: [
      { key: "name", label: "Project" },
      ...DATES,
      { key: "tools", label: "Tools used", hint: "Separate with commas.", read: names, join: ", " },
      DID,
    ],
  },
];

function factSection(spec, saved, changed) {
  const items = [];
  const list = h("div", { class: "items" });
  const more = h("button", { type: "button", class: "quiet" }, spec.add);

  function add(entry = {}) {
    const fields = {};
    const grid = h("div", { class: "grid" });
    for (const { key, label, read, join, ...rest } of spec.fields) {
      const value = read ? (entry[key] ?? []).join(join) : entry[key];
      const made = field({ label, value, oninput: changed, ...rest });
      if (read || key === "name") made.row.setAttribute("class", "field wide");
      fields[key] = { ...made, read: read ?? ((text) => text.trim()) };
      grid.append(made.row);
    }
    const name = fields.name.input;
    const remove = h("button", { type: "button", class: "quiet small" }, "Remove");
    const nameButton = () =>
      remove.setAttribute("aria-label", `Remove ${name.value.trim() || "this item"}`);
    nameButton();
    name.addEventListener("input", nameButton);
    const box = h("div", { class: "item" }, grid, remove);
    remove.addEventListener("click", () => {
      items.splice(items.indexOf(fields), 1);
      box.remove();
      changed();
      more.focus();
    });
    items.push(fields);
    list.append(box);
    return name;
  }

  more.addEventListener("click", () => {
    add().focus();
    changed();
  });
  saved.forEach((entry) => add(entry));
  return {
    items,
    el: h("section", { class: "fact-section" }, h("h2", {}, spec.title), list, more),
    read: () =>
      items.map((fields) =>
        Object.fromEntries(
          Object.entries(fields).map(([key, { input, read }]) => [key, read(input.value)]),
        ),
      ),
  };
}

/** Your name and how to reach you: the top of the resume. Never sent to a model. */
function contactSection(saved, changed) {
  const made = {
    name: field({ label: "Your name", value: saved?.name ?? "", oninput: changed }),
    email: field({ label: "Email", type: "email", value: saved?.email ?? "", oninput: changed }),
    phone: field({ label: "Phone", type: "tel", value: saved?.phone ?? "", oninput: changed }),
    links: field({
      label: "Links",
      rows: 3,
      hint: "Up to three, one per line, each starting with https://.",
      value: (saved?.links ?? []).join("\n"),
      oninput: changed,
    }),
  };
  made.links.row.setAttribute("class", "field wide");
  return {
    fields: made,
    el: h(
      "section",
      { class: "fact-section" },
      h("h2", {}, "You"),
      h(
        "p",
        { class: "muted" },
        "These head your resume. They are used for nothing else and never sent to a model.",
      ),
      h("div", { class: "grid" }, made.name.row, made.email.row, made.phone.row, made.links.row),
    ),
    read: () => ({
      name: made.name.input.value.trim(),
      email: made.email.input.value.trim(),
      phone: made.phone.input.value.trim(),
      links: lines(made.links.input.value),
    }),
  };
}

/** Returns `unsaved()`, so the app can warn before the page is left. */
export function mountFacts(element, { api }) {
  let unsaved = false;
  const heading = () => h("h1", { tabindex: "-1" }, "Your facts");
  const status = h("p", { class: "status", role: "status" });
  const changed = () => {
    unsaved = true;
    status.textContent = "Not saved yet.";
  };

  function show(facts) {
    const contact = contactSection(facts?.contact, changed);
    const parts = SECTIONS.map((spec) => ({
      key: spec.key,
      ...factSection(spec, facts?.[spec.key] ?? [], changed),
    }));
    const tools = field({
      label: "Tools and languages",
      rows: 3,
      hint: "Separate with commas or new lines.",
      value: (facts?.tools ?? []).join(", "),
      oninput: changed,
    });
    const save = h("button", { type: "submit", class: "main", onclick: submit }, "Save facts");

    async function submit(event) {
      event.preventDefault();
      save.disabled = true;
      status.textContent = "Saving…";
      for (const fields of [...parts.flatMap((part) => part.items), contact.fields]) {
        for (const { setError } of Object.values(fields)) setError(null);
      }
      const data = Object.fromEntries(parts.map((part) => [part.key, part.read()]));
      unsaved = false;
      try {
        await api.saveFacts({ ...data, tools: names(tools.input.value), contact: contact.read() });
        if (!unsaved) status.textContent = "Facts saved.";
      } catch (problem) {
        unsaved = true;
        status.textContent = `Not saved. ${problem.message}`;
        mark(problem.fields ?? {});
      } finally {
        save.disabled = false;
      }
    }

    function mark(wrong) {
      let first = null;
      for (const [path, message] of Object.entries(wrong)) {
        const [key, index, name] = path.split(".");
        const found =
          key === "contact"
            ? contact.fields[index]
            : parts.find((part) => part.key === key)?.items[index]?.[name];
        found?.setError(message);
        first ??= found?.input;
      }
      first?.focus();
    }

    element.replaceChildren(
      heading(),
      h("p", { class: "lead" }, "Drafts use only what you enter here."),
      h(
        "form",
        { class: "facts", novalidate: true, onsubmit: (event) => event.preventDefault() },
        contact.el,
        parts.map((part) => part.el),
        h("section", { class: "fact-section" }, h("h2", {}, "Tools"), tools.row),
        h("div", { class: "save-bar" }, save, status),
      ),
    );
  }

  async function load() {
    element.replaceChildren(heading(), loading("Loading your facts…"));
    try {
      show((await api.facts()).facts);
    } catch (problem) {
      element.replaceChildren(heading(), failed(problem.message, load));
    }
  }

  load();
  return { unsaved: () => unsaved, destroy() {} };
}
