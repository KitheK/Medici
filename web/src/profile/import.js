// Fill the profile from a resume: paste it (E15-9) or choose a file (E5-9), see what will go to the
// model, tick, add.
//
// The pasted text and the suggestions live in this page only. Never put them in the browser's storage.

import { failed, field, h, loading, plural } from "../app/dom.js";
import { icon } from "../app/icons.js";
import { toProfile } from "./link.js";

export const ready = true;

const TITLES = { education: "Education", experience: "Experience", projects: "Projects", skills: "Skills" };
const GROUPS = {
  languages: "Programming languages",
  frameworks: "Frameworks and libraries",
  tools: "Tools",
  other: "Other skills",
  certificates: "Certificates",
  spoken: "Spoken languages",
};
const KINDS = { internship: "Internship", "co-op": "Co-op", job: "Job", volunteer: "Volunteer" };
// The four kinds of tool share one list on the resume, so a tool is there once in any of them.
const TOOLS = ["languages", "frameworks", "tools", "other"];

const MAX_FILE = 5 * 1024 * 1024;
// Only a hint for the file window: Medici tells what a file is from its content.
const FILE_TYPES = ".pdf,.docx,.tex,.txt,.md";

const plain = (text) => (text ?? "").trim().replace(/\s+/g, " ").toLowerCase();
/** Two items are the same when nothing they both say differs. */
const alike = (keys) => (a, b) =>
  plain(a.name) === plain(b.name) &&
  keys.every((key) => !plain(a[key]) || !plain(b[key]) || plain(a[key]) === plain(b[key]));
const SAME = {
  education: alike(["degree"]),
  experience: alike(["title", "start"]),
  projects: alike(["start"]),
};

/** The skills of `value` that `saved` lacks, or null when it has them all. */
function newSkills(value, saved) {
  const fresh = {};
  for (const group of Object.keys(GROUPS)) {
    const beside = TOOLS.includes(group) ? TOOLS : [group];
    const had = new Set(beside.flatMap((key) => [...(saved[key] ?? []), ...(fresh[key] ?? [])]).map(plain));
    fresh[group] = (value[group] ?? []).filter((text) => !had.has(plain(text)) && had.add(plain(text)));
  }
  return Object.values(fresh).some((texts) => texts.length) ? fresh : null;
}

/** What adding `value` to a saved section would add, or null when it is all there. */
export function newPart(section, value, saved) {
  if (section === "skills") return newSkills(value, saved);
  return saved.some((item) => SAME[section](item, value)) ? null : value;
}

export function withAdded(section, value, saved) {
  const part = newPart(section, value, saved);
  if (!part) return saved;
  if (section !== "skills") return [...saved, part];
  return Object.fromEntries(
    Object.keys(GROUPS).map((group) => [group, [...(saved[group] ?? []), ...part[group]]]),
  );
}

function dates({ start, end, current, expected }) {
  const last = current ? "now" : end && `${end}${expected ? " (expected)" : ""}`;
  return [start, last].filter(Boolean).join(" to ");
}

const line = (label, texts) =>
  texts?.length ? h("p", {}, h("span", { class: "muted" }, `${label}: `), texts.join(", ")) : null;

function described(section, value) {
  if (section === "skills") {
    return Object.entries(GROUPS).map(([group, label]) => line(label, value[group]));
  }
  const facts = [value.degree ?? value.title, KINDS[value.kind], value.location, dates(value)];
  return [
    h("p", {}, facts.filter(Boolean).join(" · ")),
    line("Awards", value.awards),
    line("Courses", value.courses),
    line("Tools used", value.tools),
    value.bullets?.length ? h("ul", {}, value.bullets.map((text) => h("li", {}, text))) : null,
  ];
}

const button = (label, onclick, props = {}) => h("button", { type: "button", onclick, ...props }, label);

export function mount(element, { api, sections = [] }) {
  let alive = true;
  let busy = false;
  let profile = null;
  let name = "";
  let pasted = "";
  let rows = []; // The suggestions: { section, value, from, box, state, added }
  let anyAdded = false;
  const body = h("div", { class: "profile-body" });

  const ticked = () => rows.filter((row) => row.box?.checked && !row.added);
  // Once something was added, what was left without a tick was turned down.
  const unsaved = () => ticked().length > 0 || (!anyAdded && pasted.trim() !== "");

  const status = () => h("p", { class: "status", role: "status" });

  /** One step at a time. Its heading takes the focus, so the change is read out. */
  function step(title, ...parts) {
    const heading = h("h2", { tabindex: "-1" }, title);
    body.replaceChildren(h("section", { class: "import-step" }, heading, ...parts));
    heading.focus();
  }

  /** One request at a time. `problem` gets what went wrong while the page is still open. */
  async function run(note, doing, request, problem) {
    if (busy) return;
    busy = true;
    note.textContent = doing;
    try {
      await request();
    } catch (error) {
      if (!alive) return;
      note.textContent = "";
      problem(error);
    } finally {
      busy = false;
    }
  }

  const trouble = (error, ...more) =>
    h("div", { class: "notice problem", role: "alert" }, h("p", {}, error.message), ...more);
  const keyLink = (error) =>
    error.code === "model_not_set_up" && sections.includes("keys")
      ? toProfile(error)
      : null;

  // --- 1. paste ------------------------------------------------------------------------------

  function paste({ focus = true, error = null } = {}) {
    rows = [];
    const note = status();
    const notes = h("div", { class: "notes" }, error ? trouble(error) : null);
    const asksName = !profile.about.name;
    const who = asksName
      ? field({
          label: "Your name",
          value: name,
          autocomplete: "name",
          hint: "Only used to take it out of the text. It is not saved.",
          oninput: () => (name = who.input.value),
        })
      : null;
    const text = field({
      label: "The text of your resume",
      rows: 14,
      value: pasted,
      hint: "Copy it from your resume and paste it here, or choose a file above. Up to 10,000 characters, about three pages.",
      autocomplete: "off",
      spellcheck: "false", // some browsers check spelling on a server
      oninput: () => (pasted = text.input.value),
    });

    const check = (event) => {
      event?.preventDefault();
      who?.setError(null);
      text.setError(null);
      const wrong = [
        ...(who && !name.trim() ? [[who, "Enter your name, so Medici can take it out of the text."]] : []),
        ...(pasted.trim() ? [] : [[text, "Paste the text of your resume."]]),
      ];
      if (wrong.length) {
        wrong.forEach(([one, message]) => one.setError(message));
        wrong[0][0].input.focus();
        return;
      }
      notes.replaceChildren();
      const sent = pasted;
      run(
        note,
        "Taking out your details…",
        async () => {
          const answer = await api.suggestProfile(sent, askedName());
          if (!alive) return;
          note.textContent = "";
          if (pasted === sent) review(answer.will_send);
          else note.textContent = "The text changed. Take out your details again.";
        },
        (problem) => {
          const fields = { name: who, text };
          const [at, message] = Object.entries(problem.fields ?? {}).find(([key]) => fields[key]) ?? [];
          if (!at) return notes.replaceChildren(trouble(problem));
          fields[at].setError(message);
          fields[at].input.focus();
        },
      );
    };

    const heading = h("h2", { tabindex: "-1" }, "Paste or upload a resume");
    const upload = fileBox(text);
    body.replaceChildren(
      h(
        "section",
        { class: "import-step", ...upload.drop },
        heading,
        h(
          "form",
          { class: "profile-form", novalidate: true, onsubmit: (event) => event.preventDefault() },
          who?.row,
          upload.box,
          text.row,
          notes,
          h(
            "div",
            { class: "save-bar" },
            h("button", { type: "submit", class: "main", onclick: check }, "Take out my details"),
            note,
          ),
        ),
      ),
    );
    if (focus) heading.focus();
  }

  /** Choose or drop a file. Its text lands in `text`, where it can be read and put right. */
  function fileBox(text) {
    const note = status();
    const notes = h("div", { class: "notes" });
    const refuse = (message) => notes.replaceChildren(trouble({ message }));

    const read = (file) =>
      run(
        note,
        "Reading the file…",
        async () => {
          text.input.readOnly = true; // so that nothing typed meanwhile is lost
          try {
            const bytes = await file.arrayBuffer().catch(() => {
              throw new Error("This file could not be opened. Choose it again.");
            });
            const answer = await api.readResume(bytes);
            if (!alive) return;
            pasted = text.input.value = answer.text;
            text.setError(null);
            const rest = answer.shortened ? " The file was longer than fits, so the end is left out." : "";
            note.textContent = `The text of your file is below. Read it through and fix what came out wrong.${rest}`;
            text.input.focus();
            text.input.setSelectionRange?.(0, 0); // start reading at the top
            text.input.scrollTop = 0;
          } finally {
            text.input.readOnly = false;
          }
        },
        (error) => refuse(error.message),
      );

    const take = (files) => {
      if (busy || !files.length) return;
      note.textContent = "";
      notes.replaceChildren();
      const [file] = files;
      if (files.length > 1) return refuse("Choose one file at a time.");
      if (file.size > MAX_FILE) return refuse("This file is too big. Medici reads files up to 5 MB.");
      if (!pasted.trim()) return read(file);
      const answered = (then) => () => {
        if (busy) return;
        notes.replaceChildren();
        then();
      };
      const replace = button("Replace my text", answered(() => read(file)), { class: "main small" });
      const keep = button("Keep my text", answered(() => text.input.focus()), { class: "quiet small" });
      notes.replaceChildren(
        h(
          "div",
          { class: "notice", role: "alert" },
          h("p", {}, "There is already text in the box. Replace it with the text of this file?"),
          h("div", { class: "actions" }, replace, keep),
        ),
      );
      replace.focus();
    };

    const picker = h("input", {
      type: "file",
      class: "import-picker",
      accept: FILE_TYPES,
      "aria-label": "Resume file",
      onchange: () => {
        const files = [...picker.files];
        picker.value = ""; // so that the same file can be chosen again
        take(files);
      },
    });
    const box = h(
      "div",
      { class: "import-file" },
      button([icon("resume"), "Choose a file: PDF, Word, LaTeX or text"], () => picker.click(), {
        class: "quiet with-icon",
      }),
      picker,
      h("p", { class: "hint" }, "Or drop it here. Up to 5 MB. Medici reads it on this computer and does not keep it."),
      note,
      notes,
    );
    // Text dragged into the box below still works as usual: only files are taken.
    const over = (on) => (event) => {
      if (![...(event.dataTransfer?.types ?? [])].includes("Files")) return false;
      event.preventDefault(); // or the browser would open the file and leave Medici
      box.classList.toggle("over", on);
      return true;
    };
    const drop = {
      ondragover: over(true),
      ondragleave: over(false),
      ondrop: (event) => over(false)(event) && take([...event.dataTransfer.files]),
    };
    return { box, drop };
  }

  const askedName = () => profile.about.name || name.trim();

  // --- 2. see what will be sent -----------------------------------------------------------------

  function review(cleaned) {
    const note = status();
    const notes = h("div", { class: "notes" });
    const find = () =>
      run(
        note,
        "Sorting your resume. This can take a minute…",
        async () => {
          const answer = await api.suggestProfile(cleaned, askedName(), { send: true });
          if (alive) choose(answer);
        },
        (error) => {
          if (error.code === "not_cleaned") paste({ error });
          else notes.replaceChildren(trouble(error, keyLink(error)));
        },
      );
    step(
      "Check what the model will see",
      h(
        "p",
        {},
        "This is the exact text, with your name, emails, phone numbers and links taken out. Medici takes out too much rather than too little.",
      ),
      h(
        "p",
        { class: "with-icon caution" },
        icon("caution"),
        "Look for anything else that should stay private, such as your address or another person's name. To take it out, change your text.",
      ),
      h(
        "pre",
        { class: "import-text", tabindex: "0", role: "region", "aria-label": "The text the model will see" },
        cleaned,
      ),
      notes,
      h(
        "div",
        { class: "save-bar" },
        button("Get suggestions", find, { class: "main" }),
        button("Change the text", () => busy || paste(), { class: "quiet" }),
        note,
      ),
      h("p", { class: "muted" }, "Nothing leaves this computer until you press Get suggestions. Then this text goes to the AI service you chose under Keys, with your key."),
    );
  }

  // --- 3. tick and add --------------------------------------------------------------------------

  function choose({ suggestions, dropped = 0 }) {
    rows = suggestions.filter(({ section }) => section in TITLES).map((one) => ({ ...one, added: false }));
    const left =
      dropped > 0
        ? h(
            "p",
            { class: "muted" },
            `Medici left out ${plural(dropped, "piece")} of the answer that did not match your text word for word.`,
          )
        : null;
    if (!rows.length) {
      step(
        "No suggestions",
        h("p", {}, "The model found nothing it could copy into your profile. Your text is still here."),
        left,
        h("div", { class: "actions" }, button("Change the text", () => paste(), { class: "quiet" })),
      );
      return;
    }
    const note = status();
    const notes = h("div", { class: "notes" });
    const add = button("Add what I ticked", () => save(note, notes), { class: "main" });
    step(
      "Tick what is right",
      h(
        "p",
        {},
        "Each suggestion shows the line of your text it came from. Only what you tick is added, after what you already have. You can change it in its section later.",
      ),
      left,
      Object.entries(TITLES).map(([section, title]) => {
        const mine = rows.filter((row) => row.section === section);
        if (!mine.length) return null;
        return h(
          "section",
          { class: "import-group" },
          h("h3", {}, title),
          h("ul", { class: "items" }, mine.map(suggestion)),
        );
      }),
      notes,
      h("div", { class: "save-bar" }, add, button("Start again", again, { class: "quiet" }), note),
    );
    refresh();
  }

  function suggestion(row, n) {
    const { section, value, from } = row;
    const id = `suggestion-${section}-${n}`;
    row.box = h("input", { type: "checkbox", id, "aria-describedby": `${id}-from` });
    row.state = h("span", { class: "tag good with-icon", hidden: true });
    row.what = h("div", { class: "import-value" });
    row.el = h(
      "li",
      { class: "item" },
      h(
        "div",
        { class: "item-head" },
        h("div", { class: "field check" }, row.box, h("label", { for: id }, value.name ?? `Skills ${n + 1}`)),
        row.state,
      ),
      row.what,
      h("p", { class: "import-from", id: `${id}-from` }, h("span", { class: "muted" }, "From your text: "), h("q", {}, from)),
    );
    return row.el;
  }

  /** Say what is already there, and show of the skills only the ones that would be new. */
  function refresh() {
    for (const row of rows) {
      const part = row.added ? null : newPart(row.section, row.value, profile[row.section]);
      row.what.replaceChildren(...described(row.section, part ?? row.value).filter(Boolean));
      row.state.hidden = Boolean(part);
      row.box.disabled = !part;
      if (part) continue;
      row.box.checked = false;
      row.state.replaceChildren(icon("yes"), row.added ? "Added" : "Already in your profile");
    }
  }

  function again() {
    if (busy) return;
    if (ticked().length && !globalThis.confirm("Start again without adding what you ticked?")) return;
    pasted = "";
    anyAdded = false;
    paste();
  }

  function save(note, notes, { latest = false } = {}) {
    if (busy) return;
    notes.replaceChildren();
    if (!ticked().length) {
      note.textContent = "Tick at least one suggestion first.";
      return;
    }
    let count = 0;
    run(
      note,
      "Adding…",
      async () => {
        if (latest) {
          profile = await api.profile();
          if (!alive) return;
          refresh();
        }
        for (const section of Object.keys(TITLES)) {
          // Only these are marked as added: a box can be ticked while the save is on its way.
          const going = ticked().filter((row) => row.section === section);
          if (!going.length) continue;
          const value = going.reduce((saved, row) => withAdded(section, row.value, saved), profile[section]);
          profile = await api.saveProfile(section, profile.version, value);
          count += going.length;
          anyAdded = true;
          if (!alive) return;
          going.forEach((row) => (row.added = true));
          refresh();
        }
        pasted = "";
        note.textContent = count
          ? `Added ${plural(count, "suggestion")} to your profile.`
          : "Everything you ticked is already in your profile.";
        notes.replaceChildren(links());
      },
      (error) => {
        const before = count ? `Added ${plural(count, "suggestion")} before this. ` : "";
        if (error.code === "changed_elsewhere") {
          note.textContent = `${before}Not added yet.`;
          notes.replaceChildren(
            trouble(
              { message: "Your profile was saved somewhere else first, such as in another tab. Your ticks are still here." },
              button("Add them to the latest profile", () => save(note, notes, { latest: true }), {
                class: "quiet small",
              }),
            ),
          );
          return;
        }
        note.textContent = `${before}Not added.`;
        const why = [...new Set(Object.values(error.fields ?? {}))];
        notes.replaceChildren(trouble(error, why.map((text) => h("p", {}, text))));
      },
    );
  }

  const links = () =>
    h(
      "p",
      { class: "import-links" },
      "Look them over in ",
      Object.entries(TITLES)
        .filter(([key]) => sections.includes(key) && rows.some((row) => row.added && row.section === key))
        .flatMap(([key, title], n) => [n ? ", " : null, h("a", { href: `#/profile/${key}` }, title)]),
      ".",
    );

  async function load() {
    body.replaceChildren(loading("Loading your profile…"));
    try {
      profile = await api.profile();
    } catch (problem) {
      if (alive) body.replaceChildren(failed(problem.message, load));
      return;
    }
    if (alive) paste({ focus: false });
  }

  element.replaceChildren(
    h("h1", { tabindex: "-1" }, "Fill from a resume"),
    h("p", { class: "lead" }, "Paste or upload a resume you already have, and tick what goes in your profile."),
    body,
  );
  load();
  return {
    unsaved,
    destroy() {
      alive = false;
      pasted = "";
      name = "";
      rows = [];
    },
  };
}
