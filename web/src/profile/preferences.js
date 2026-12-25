// Places, words to look for, how emails end, and the theme (E15-7).

import { failed, field, h, loading } from "../app/dom.js";
import * as top from "../app/theme.js";

export const ready = true;

const split = (text, separator) => [
  ...new Set(
    text
      .split(separator)
      .map((part) => part.trim())
      .filter(Boolean),
  ),
];
const words = { read: (text) => split(text, /[\n,]/), show: (list) => (list ?? []).join(", ") };
const one = { read: (text) => text.trim(), show: (value) => value ?? "" };

const FIELDS = {
  places: {
    label: "Places",
    rows: 3,
    hint: "One per line, such as Toronto, ON, or a province.",
    // A place holds a comma, so only a new line separates two.
    read: (text) => split(text, "\n"),
    show: (list) => (list ?? []).join("\n"),
  },
  remote: {
    label: "Remote work",
    options: [
      ["any", "Remote or on site"],
      ["remote", "Remote only"],
      ["on_site", "On site only"],
    ],
    ...one,
    show: (value) => value || "any",
  },
  show_words: {
    label: "Words to look for in job titles",
    rows: 2,
    hint: "Separate with commas or new lines. “intern” also finds “internship”.",
    ...words,
  },
  hide_words: {
    label: "Words to hide in job titles",
    rows: 2,
    hint: "Separate with commas or new lines. Whole words only.",
    ...words,
  },
  sign_off: {
    label: "How emails end",
    placeholder: "Best,",
    hint: "The line above your name.",
    ...one,
  },
  theme: {
    label: "Theme",
    options: [
      ["system", "Same as the computer"],
      ["light", "Light"],
      ["dark", "Dark"],
    ],
    hint: "A choice made here is used once saved. The button at the top changes it at once, in this browser only.",
    ...one,
    show: (value) => value || "system",
  },
};

export function mount(
  element,
  { api, useTheme = top.useTheme, chosenTheme = top.chosenTheme, followTheme = top.followTheme },
) {
  let open = true;
  let savedTheme = "system";
  let version = null;
  let edits = 0;
  let savedAt = 0; // The number of edits that are saved.
  let busy = false;
  let themeChosen = false;
  const heading = () => h("h1", { tabindex: "-1" }, "Preferences");
  const status = h("p", { class: "status", role: "status" });
  const clash = h("div", { class: "notice", role: "alert", hidden: true });
  const unsaved = () => edits !== savedAt;

  const fields = Object.fromEntries(
    Object.entries(FIELDS).map(([name, { read, show, ...props }]) => {
      const changed = () => {
        edits += 1;
        if (name === "theme") themeChosen = true;
        if (!busy) status.textContent = "Not saved yet.";
      };
      return [name, { ...field({ ...props, oninput: changed }), read, show }];
    }),
  );
  const save = h("button", { type: "submit", class: "main", onclick: submit }, "Save preferences");

  function fill(profile) {
    version = profile.version;
    const saved = profile.preferences ?? {};
    for (const [name, { input, show, setError }] of Object.entries(fields)) {
      input.value = show(saved[name]);
      setError(null);
    }
    savedAt = edits;
    themeChosen = false;
    savedTheme = fields.theme.show(saved.theme);
    showTheme();
  }

  /** The button at the top comes first in this browser, so its choice is the one to show. */
  function showTheme() {
    if (!themeChosen) fields.theme.input.value = chosenTheme() ?? savedTheme;
  }

  function submit(event) {
    event.preventDefault();
    return run("Saving…", store);
  }

  /** One request at a time. A failure leaves everything typed where it is. */
  async function run(doing, request) {
    if (busy) return;
    busy = true;
    status.textContent = doing;
    for (const { setError } of Object.values(fields)) setError(null);
    try {
      await request();
    } catch (problem) {
      if (!open) return;
      if (problem.code === "changed_elsewhere") showClash();
      else status.textContent = `Not saved. ${problem.message}`;
      mark(problem.fields ?? {});
    } finally {
      busy = false;
    }
  }

  async function store() {
    const sent = edits;
    const theme = themeChosen ? fields.theme.input.value : null;
    const value = Object.fromEntries(
      Object.entries(fields).map(([name, { input, read }]) => [name, read(input.value)]),
    );
    // What the button at the top chose is for this browser. It is not saved with the rest.
    if (!themeChosen) value.theme = savedTheme;
    const profile = await api.saveProfile("preferences", version, value);
    if (theme) useTheme(theme, "preferences");
    if (!open) return;
    closeClash();
    if (edits === sent) {
      fill(profile);
      status.textContent = "Preferences saved.";
    } else {
      version = profile.version;
      savedAt = sent;
      status.textContent = "Not saved yet.";
    }
  }

  function showClash() {
    status.textContent = "Not saved.";
    const mine = h("button", { type: "button", class: "main small" }, "Save mine");
    const theirs = h("button", { type: "button", class: "quiet small" }, "Show what is saved");
    mine.addEventListener("click", () =>
      run("Saving…", async () => {
        version = (await api.profile()).version;
        await store();
      }),
    );
    theirs.addEventListener("click", () =>
      run("Loading…", async () => {
        const profile = await api.profile();
        if (!open) return;
        fill(profile);
        closeClash();
        status.textContent = "These are the saved preferences.";
      }),
    );
    clash.replaceChildren(
      h(
        "p",
        {},
        "Your profile was saved somewhere else, such as another tab, after you opened this page. What you typed is still here.",
      ),
      h("div", { class: "actions" }, mine, theirs),
    );
    clash.hidden = false;
  }

  function closeClash() {
    if (clash.hidden) return;
    clash.hidden = true;
    clash.replaceChildren();
    save.focus();
  }

  /** Paths look like `preferences.sign_off` or `preferences.places.0`. */
  function mark(wrong) {
    let first = null;
    for (const [path, message] of Object.entries(wrong)) {
      const found = fields[path.split(".")[1]];
      found?.setError(message);
      first ??= found?.input;
    }
    first?.focus();
  }

  async function load() {
    element.replaceChildren(heading(), loading("Loading your preferences…"));
    try {
      const profile = await api.profile();
      if (!open) return;
      fill(profile);
      element.replaceChildren(
        heading(),
        h(
          "p",
          { class: "lead" },
          "What you look for in a role, kept on this computer. Use my preferences, above the role list, applies the first four. It never deletes a role.",
        ),
        h(
          "form",
          { class: "narrow", novalidate: true, onsubmit: (event) => event.preventDefault() },
          Object.values(fields).map(({ row }) => row),
          clash,
          h("div", { class: "save-bar" }, save, status),
        ),
      );
    } catch (problem) {
      if (open) element.replaceChildren(heading(), failed(problem.message, load));
    }
  }

  const stopWatching = followTheme(() => {
    themeChosen = false; // The button was pressed last, so it wins.
    showTheme();
  });
  load();
  return {
    unsaved,
    destroy() {
      open = false;
      stopWatching();
    },
  };
}
