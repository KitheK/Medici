// The resume: sections, entries and bullets to add, edit, reorder and remove, beside its PDF.

import { failed, h, loading } from "../app/dom.js";
import { icon } from "../app/icons.js";
import { approvalScreen, changedBullets } from "../resume/approval.js";
import { problemNotice, quietField, saveStatus, warningBox } from "./parts.js";
import { createSaver, later } from "./saver.js";

const SECTIONS = [
  {
    key: "education",
    title: "Education",
    one: "Education",
    add: "Add an education entry",
    fields: [
      ["school", "School"],
      ["degree", "Degree"],
      ["dates", "Dates"],
      ["location", "Place"],
    ],
    lists: [
      ["awards", "Awards"],
      ["courses", "Relevant courses"],
    ],
  },
  {
    key: "experience",
    title: "Experience",
    one: "Experience",
    add: "Add an experience entry",
    fields: [
      ["employer", "Employer"],
      ["title", "Title"],
      ["dates", "Dates"],
      ["location", "Place"],
    ],
    bullets: true,
  },
  {
    key: "projects",
    title: "Projects",
    one: "Project",
    add: "Add a project",
    fields: [
      ["name", "Name"],
      ["dates", "Dates"],
      ["link", "Link"],
    ],
    tools: true,
    bullets: true,
  },
];

const LISTS = [
  { key: "skills", title: "Skills", one: "Skill" },
  { key: "certificates", title: "Certificates", one: "Certificate" },
  { key: "spoken_languages", title: "Spoken languages", one: "Spoken language" },
];

const blank = (spec) => ({
  ...Object.fromEntries(spec.fields.map(([key]) => [key, ""])),
  ...Object.fromEntries((spec.lists ?? []).map(([key]) => [key, []])),
  ...(spec.tools ? { tools: [] } : {}),
  ...(spec.bullets ? { bullets: [] } : {}),
});

const move = (list, from, to) => {
  if (to < 0 || to >= list.length) return false;
  list.splice(to, 0, ...list.splice(from, 1));
  return true;
};

function smallButton(label, name, onclick, shape = null) {
  return h(
    "button",
    {
      type: "button",
      class: shape ? "quiet small with-icon" : "quiet small",
      "aria-label": name,
      onclick,
    },
    ...(shape ? [icon(shape)] : []),
    label,
  );
}

/** The editor keeps the content; every change saves it whole, the way the server stores it. */
export function resumeEditor({ listingId, draft, api, delay, createUrl, revokeUrl }) {
  const el = h("section", { class: "draft-part", "aria-labelledby": "resume-heading" });
  const heading = h("h3", { id: "resume-heading" }, "Resume");
  let content = null;
  let saver = null;
  let slots = new Map();
  let warnings = [];
  let alive = true;
  let previewUrl = null;
  let previewTimer = null;
  let previewOpen = true;
  let downloaded = null;
  let downloadTimer = null;

  const frame = h("iframe", { title: "Resume preview", class: "pdf", hidden: true });
  const previewNote = h("div", { class: "preview-note", role: "status" });
  const downloadStatus = h("p", { class: "status", role: "status", "aria-live": "polite" });
  const download = h(
    "button",
    { type: "button", class: "quiet with-icon", onclick: downloadPdf },
    icon("download"),
    "Download PDF",
  );
  // The start screen borrows `download`; the editor puts it back here when it draws.
  const downloadRow = h("div", { class: "actions" }, download);
  const togglePreview = h("button", { type: "button", class: "quiet small with-icon", onclick: flipPreview });
  const preview = h(
    "aside",
    { class: "preview", "aria-label": "PDF preview" },
    h("div", { class: "actions" }, togglePreview),
    previewNote,
    frame,
    downloadRow,
    downloadStatus,
  );

  function syncPreviewVisibility() {
    frame.hidden = !previewOpen;
    download.hidden = !previewOpen;
    download.parentNode.hidden = !previewOpen;
    preview.classList?.toggle?.("is-collapsed", !previewOpen);
    togglePreview.replaceChildren(
      icon("resume"),
      previewOpen ? "Hide preview" : "Show preview",
    );
  }

  function flipPreview() {
    previewOpen = !previewOpen;
    syncPreviewVisibility();
  }
  const status = saveStatus(() => saver.retry());
  const general = warningBox();
  const form = h("div", { class: "resume-form" });

  // --- the PDF ---------------------------------------------------------------------------

  async function refreshPreview() {
    if (!content) return;
    previewNote.replaceChildren(loading("Making the PDF…"));
    try {
      const blob = await api.resumePdf(listingId);
      if (!alive) return;
      if (previewUrl) revokeUrl(previewUrl);
      previewUrl = createUrl(blob);
      frame.setAttribute("src", previewUrl);
      frame.hidden = false;
      previewNote.replaceChildren();
    } catch (problem) {
      if (!alive) return;
      frame.hidden = true;
      previewNote.replaceChildren(
        h("div", { class: "notice problem" }, h("p", {}, problem.message), couldLeaveOut(problem)),
      );
    }
  }

  /**
   * For a resume over one page: the bullets that share least with the posting. Each is a button
   * that goes to its bullet; whether to remove it is up to the user.
   */
  function couldLeaveOut({ code, problems }) {
    if (code !== "too_long" || !problems?.length) return null;
    return h(
      "div",
      { class: "leave-out" },
      h("p", {}, "These bullets share least with the posting. You could leave one out:"),
      h(
        "ul",
        {},
        problems.map((text) => {
          const place = text.slice(0, text.indexOf(":"));
          return h(
            "li",
            {},
            h("p", {}, text),
            smallButton("Go to it", `Go to ${place}`, () => findByName(form, place)?.focus()),
          );
        }),
      ),
    );
  }

  function previewSoon() {
    if (!alive) return; // the last save can finish after the editor has closed
    clearTimeout(previewTimer);
    previewTimer = later(refreshPreview, delay * 2);
  }

  /** Give back the memory of the last download. The browser has read it by then. */
  function letGo() {
    clearTimeout(downloadTimer);
    if (downloaded) revokeUrl(downloaded);
    downloaded = null;
  }

  async function downloadPdf() {
    download.disabled = true;
    downloadStatus.textContent = "";
    try {
      await saver?.flush();
      const file = await api.resumePdf(listingId);
      if (!alive) return;
      letGo();
      const url = createUrl(file);
      downloaded = url;
      const link = h("a", { href: url, download: "resume.pdf", hidden: true });
      el.append(link);
      link.click?.();
      link.remove();
      downloadTimer = setTimeout(letGo, 60_000);
    } catch (problem) {
      downloadStatus.className = "status tone-warn with-icon";
      downloadStatus.replaceChildren(icon("caution"), problem.message);
    } finally {
      download.disabled = false;
    }
  }

  // --- warnings --------------------------------------------------------------------------

  function fillWarnings(list) {
    warnings = list;
    const grouped = new Map();
    for (const { section, index, bullet, message } of list) {
      const key = section === null ? "general" : `${section}:${index}:${bullet ?? ""}`;
      const where = slots.has(key) ? key : "general";
      grouped.set(where, [...(grouped.get(where) ?? []), message]);
    }
    general.fill(grouped.get("general") ?? []);
    for (const [key, box] of slots) box.fill(grouped.get(key) ?? []);
  }

  function slot(key) {
    const box = warningBox();
    slots.set(key, box);
    return box.el;
  }

  // --- the form --------------------------------------------------------------------------

  function changed() {
    status.dirty();
    saver.change(structuredClone(content));
  }

  /** Redraw after adding, moving or removing, and put the focus on `focusLabel`. */
  function rebuild(focusLabel) {
    draw();
    changed();
    const target = focusLabel && findByName(form, focusLabel);
    target?.focus();
  }

  function textInput(context, label, read, write, props = {}) {
    const made = quietField({ context, label, value: read(), ...props });
    made.input.addEventListener("input", () => {
      write(made.input.value);
      changed();
    });
    return made;
  }

  function bulletList(spec, entry, place) {
    const rows = entry.bullets.map((text, b) => {
      const name = `${place}, bullet ${b + 1}`;
      const made = textInput(place, `Bullet ${b + 1}`, () => text, (value) => {
        entry.bullets[b] = value;
      }, { rows: 2 });
      made.row.setAttribute("class", "field grow");
      return h(
        "div",
        { class: "bullet" },
        made.row,
        h(
          "div",
          { class: "tools" },
          smallButton("↑", `Move ${name} up`, () => move(entry.bullets, b, b - 1) && rebuild(`Move ${place}, bullet ${b} up`)),
          smallButton("↓", `Move ${name} down`, () => move(entry.bullets, b, b + 1) && rebuild(`Move ${place}, bullet ${b + 2} down`)),
          smallButton("Remove", `Remove ${name}`, () => {
            entry.bullets.splice(b, 1);
            rebuild(`Add a bullet to ${place}`);
          }),
        ),
        slot(`${spec.key}:${entry.__index}:${b}`),
      );
    });
    return h(
      "div",
      { class: "bullets" },
      rows,
      smallButton(
        "Add a bullet",
        `Add a bullet to ${place}`,
        () => {
          entry.bullets.push("");
          rebuild();
          findByName(form, `${place}, Bullet ${entry.bullets.length}`)?.focus();
        },
        "plus",
      ),
    );
  }

  function entryBox(spec, entry, n) {
    const place = `${spec.one} ${n + 1}`;
    const list = content[spec.key];
    entry.__index = n;
    const fields = spec.fields.map(([key, label]) =>
      textInput(place, label, () => entry[key] ?? "", (value) => {
        entry[key] = value;
      }).row,
    );
    if (spec.tools) {
      fields.push(
        textInput(place, "Tools", () => entry.tools.join(", "), (value) => {
          entry.tools = value.split(",").map((tool) => tool.trim()).filter(Boolean);
        }, { hint: "Separate with commas." }).row,
      );
    }
    for (const [key, label] of spec.lists ?? []) {
      fields.push(
        textInput(place, label, () => (entry[key] ?? []).join("\n"), (value) => {
          entry[key] = value.split("\n").map((line) => line.trim()).filter(Boolean);
        }, { rows: 2, hint: "One per line." }).row,
      );
    }
    return h(
      "div",
      { class: "entry", "data-entry": `${spec.key}-${n}` },
      h(
        "div",
        { class: "entry-head" },
        h("h5", {}, entry[spec.fields[0][0]]?.trim() || place),
        h(
          "div",
          { class: "tools" },
          smallButton("↑", `Move ${place} up`, () => move(list, n, n - 1) && rebuild(`Move ${spec.one} ${n} up`)),
          smallButton("↓", `Move ${place} down`, () => move(list, n, n + 1) && rebuild(`Move ${spec.one} ${n + 2} down`)),
          smallButton("Remove", `Remove ${place}`, () => {
            list.splice(n, 1);
            rebuild(spec.add);
          }),
        ),
      ),
      slot(`${spec.key}:${n}:`),
      h("div", { class: "grid" }, fields),
      spec.bullets ? bulletList(spec, entry, place) : null,
    );
  }

  function sectionBox(spec) {
    return h(
      "section",
      { class: "resume-section" },
      h("h4", {}, spec.title),
      content[spec.key].map((entry, n) => entryBox(spec, entry, n)),
      h(
        "button",
        {
          type: "button",
          class: "quiet small with-icon",
          onclick: () => {
            content[spec.key].push(blank(spec));
            rebuild(`Remove ${spec.one} ${content[spec.key].length}`);
          },
        },
        icon("plus"),
        spec.add,
      ),
    );
  }

  /** A plain list, such as the skills: one box for each item. */
  function listBox({ key, title, one }) {
    const list = content[key];
    const add = `Add a ${one.toLowerCase()}`;
    const rows = list.map((item, n) =>
      h(
        "div",
        { class: "skill" },
        textInput(`${one} ${n + 1}`, "", () => item, (value) => {
          list[n] = value;
        }).row,
        smallButton("Remove", `Remove ${one} ${n + 1}`, () => {
          list.splice(n, 1);
          rebuild(add);
        }),
        slot(`${key}:${n}:`),
      ),
    );
    return h(
      "section",
      { class: "resume-section" },
      h("h4", {}, title),
      h("div", { class: "skills" }, rows),
      h(
        "button",
        {
          type: "button",
          class: "quiet small with-icon",
          onclick: () => {
            list.push("");
            rebuild();
            findByName(form, `${one} ${list.length}`)?.focus();
          },
        },
        icon("plus"),
        add,
      ),
    );
  }

  function draw() {
    slots = new Map();
    form.replaceChildren(...SECTIONS.map(sectionBox), ...LISTS.map(listBox));
    fillWarnings(warnings);
  }

  // --- start -----------------------------------------------------------------------------

  function show(current) {
    content = structuredClone(current.content);
    // A resume saved before some of these existed does not have them.
    for (const { key } of [...SECTIONS, ...LISTS]) content[key] ??= [];
    saver = createSaver({
      delay,
      // Only the fields the server knows: helper keys such as __index stay here.
      save: async (latest, options) =>
        (await api.saveDraft(listingId, "resume", clean(latest), options)).warnings,
      show: (state, detail) => {
        status.show(state, detail);
        if (state === "saved") {
          fillWarnings(detail);
          previewSoon();
        }
      },
    });
    warnings = current.warnings ?? [];
    downloadRow.append(download);
    draw();
    el.replaceChildren(
      heading,
      h("div", { class: "resume-layout" }, h("div", {}, general.el, form, status.el), preview),
    );
    syncPreviewVisibility();
    refreshPreview();
  }

  async function create() {
    el.replaceChildren(heading, loading("Writing a first draft from your facts…"));
    let made;
    try {
      made = (await api.createDraft(listingId, "resume", {})).draft;
    } catch (problem) {
      start(problemNotice(problem));
      return;
    }
    await approve(made);
  }

  /** A new draft goes to the editor, and out as a PDF, only once each changed bullet is decided. */
  async function approve(made) {
    el.replaceChildren(heading, loading("Comparing the draft with your profile…"));
    let profile;
    try {
      profile = await api.profile();
    } catch {
      if (!alive) return;
      el.replaceChildren(
        heading,
        failed(
          "Medici could not read your profile, so it cannot show what the draft changed yet.",
          () => approve(made),
        ),
      );
      return;
    }
    if (!alive) return;
    if (!changedBullets(profile, made.content).length) {
      show(made);
      return;
    }
    const screen = approvalScreen({
      profile,
      resume: made.content,
      onDone: async (content) => {
        el.replaceChildren(heading, loading("Saving your choices…"));
        try {
          const { warnings: found } = await api.saveDraft(listingId, "resume", content);
          if (alive) show({ ...made, content, warnings: found ?? [] });
        } catch (problem) {
          if (alive) el.replaceChildren(heading, problemNotice(problem), screen.el);
        }
      },
    });
    el.replaceChildren(heading, screen.el);
  }

  function start(notice = null) {
    el.replaceChildren(
      ...[heading, notice].filter(Boolean),
      h("p", { class: "muted" }, "A one-page resume built only from your own facts."),
      h(
        "div",
        { class: "actions" },
        h(
          "button",
          { type: "button", class: "main with-icon", onclick: () => create() },
          icon("resume"),
          "Draft a resume",
        ),
        download,
      ),
    );
  }

  if (draft) show(draft);
  else start();

  return {
    el,
    flush: (options) => saver?.flush(options),
    unsaved: () => saver?.unsaved() ?? false,
    destroy() {
      alive = false;
      saver?.stop();
      clearTimeout(previewTimer);
      letGo();
      if (previewUrl) revokeUrl(previewUrl);
    },
  };
}

function clean(content) {
  const out = Object.fromEntries(LISTS.map(({ key }) => [key, content[key]]));
  for (const spec of SECTIONS) {
    out[spec.key] = content[spec.key].map(({ __index, ...entry }) => entry);
  }
  return out;
}

/** The control whose accessible name, or label, is exactly `name`. */
function findByName(root, name) {
  const visit = (node) => {
    if (!node.childNodes) return null;
    if (node.getAttribute?.("aria-label") === name) return node;
    if (node.tagName === "LABEL" && node.textContent.replace(/\s+/g, " ").trim() === name) {
      return findById(root, node.getAttribute("for"));
    }
    for (const child of node.childNodes) {
      const found = visit(child);
      if (found) return found;
    }
    return null;
  };
  return visit(root);
}

function findById(root, id) {
  if (root.getAttribute?.("id") === id) return root;
  for (const child of root.childNodes ?? []) {
    const found = findById(child, id);
    if (found) return found;
  }
  return null;
}
