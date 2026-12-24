// Add, replace, test and remove keys. A key never stays in the page after it is saved (E15-7).

import { failed, field, h, link, loading } from "../app/dom.js";
import { icon } from "../app/icons.js";

export const ready = true;

/** What each key is for, in the user's words. `variable` is its name in the terminal. */
const CARDS = {
  anthropic: {
    title: "Anthropic key",
    variable: "ANTHROPIC_API_KEY",
    purpose: "Finds people for a role, and writes emails and resumes.",
    without:
      "Without it, you can still browse and add roles, track applications, and see drafts and people you already have.",
    where: ["Make one in the ", ["https://platform.claude.com/settings/keys", "Claude Console"], "."],
    cost: "You pay Anthropic for what Medici uses. Its site lists the prices.",
  },
  logos: {
    title: "Logo.dev secret key",
    variable: "MEDICI_LOGO_KEY",
    purpose: "Shows company logos. Only a company's name goes to Logo.dev.",
    without: "Without it, everything works, and you see two letters in place of each logo.",
    where: [
      "Copy the secret key, which starts with sk_, from your dashboard at ",
      ["https://www.logo.dev", "Logo.dev"],
      ".",
    ],
    cost: "Logo.dev has a free plan.",
  },
  opt_outs: {
    title: "Opt-out key",
    variable: "MEDICI_SUPPRESSION_KEY",
    purpose: "Lets Medici recognise people who asked to be left out, without keeping their names.",
    without: "Without it, Medici cannot find people or record an opt-out.",
    where: ["Medici makes this one for you, on this computer."],
    cost: "It costs nothing.",
  },
};

const STATES = {
  set: { medici: ["good", "yes", "Set here"], terminal: ["good", "yes", "Set in the terminal"] },
  not_set: ["", "lack", "Not set"],
  lost: ["warn", "caution", "Lost"],
};
const RESULTS = {
  accepted: ["good", "yes", "Accepted at the last test"],
  refused: ["warn", "caution", "Refused at the last test"],
};
const AFTER_TEST = {
  accepted: "The service accepts this key.",
  refused: "The service refused this key. Replace it with a new one.",
  unreachable: "Medici could not reach the service, so this says nothing about the key. Try again later.",
};
// The key is no longer as this card shows it, so ask again.
const OUT_OF_DATE = new Set(["fixed", "already_set", "lost", "not_set"]);

const tag = ([tone, shape, words]) =>
  h("span", { class: `tag with-icon ${tone}`.trim() }, icon(shape), words);

function explain({ name, state, from }) {
  const { variable } = CARDS[name];
  if (name === "opt_outs") {
    if (state === "lost") {
      return "People have asked to be left out, but the key that remembers them is missing or cannot be read. Put the old key back. A new one would forget them, so Medici does not offer it.";
    }
    if (from === "terminal" && state === "not_set") {
      return `The terminal holds an opt-out key that Medici cannot use. Correct or remove ${variable} (or ${variable}_FILE) there, then start Medici again. The key must be at least 32 characters long.`;
    }
    if (state === "set") {
      return "This key cannot be shown, replaced or removed here: without it, Medici would forget every opt-out.";
    }
    return null;
  }
  if (from === "terminal") {
    return `The key in ${variable} is used, even if one is also saved here. To change it, change it in the terminal and start Medici again.`;
  }
  return null;
}

function keyCard(first, { api, alive }) {
  const { name } = first;
  const words = CARDS[name];
  let key = first;
  let result = null; // The last test's answer. It lives only in this page.
  let entry = null; // The field a key is typed in, while there is one.
  let busy = false;

  const tags = h("p", { class: "key-tags" });
  const note = h("p", { hidden: true });
  const controls = h("div", { class: "key-controls" });
  const status = h("p", { class: "status", role: "status" });
  const el = h(
    "section",
    { class: "panel key-card" },
    h("div", { class: "key-head" }, h("h2", {}, words.title), tags),
    h("p", {}, words.purpose),
    h("p", {}, words.without),
    h(
      "p",
      { class: "muted" },
      words.where.map((part) => (Array.isArray(part) ? link(...part) : part)),
      ` ${words.cost}`,
    ),
    note,
    controls,
    status,
  );

  const action = (label, onclick, look = "quiet", shape = null) =>
    h("button", { type: "button", class: `${look} small`, onclick }, shape && icon(shape), label);

  function forget() {
    if (entry) entry.input.value = "";
    entry = null;
  }

  /** Show these controls. When the one in use has gone, focus moves to the first new one. */
  function show(...items) {
    controls.replaceChildren(...items);
    const now = document.activeElement;
    if (busy || !opened || (now?.isConnected && now !== document.body)) return;
    (entry?.input ?? controls.querySelector?.("button") ?? null)?.focus();
  }

  function draw() {
    forget();
    const { state, from } = key;
    const shown = STATES[state];
    tags.replaceChildren(
      tag(Array.isArray(shown) ? shown : shown[from]),
      ...(RESULTS[result] ? [tag(RESULTS[result])] : []),
    );
    note.textContent = explain(key) ?? "";
    note.hidden = !note.textContent;
    if (name === "opt_outs") {
      show(...(state === "not_set" && !from ? [action("Create key", create, "main", "plus")] : []));
    } else if (state === "not_set") {
      enter("Key", "Add key");
    } else {
      show(
        h(
          "div",
          { class: "actions" },
          action("Test", test),
          ...(from === "medici"
            ? [action("Replace", replace), action("Remove", confirmRemove, "quiet", "remove")]
            : []),
        ),
      );
    }
  }

  function enter(label, submit, cancel = null) {
    entry = field({ label, type: "password", autocomplete: "off", spellcheck: "false" });
    show(
      h(
        "form",
        { class: "key-form", novalidate: true, onsubmit: (event) => event.preventDefault() },
        entry.row,
        h(
          "div",
          { class: "actions" },
          h("button", { type: "submit", class: "main small", onclick: save }, submit),
          cancel,
        ),
      ),
    );
  }

  function replace() {
    if (busy) return;
    status.textContent = "";
    enter("New key", "Save key", action("Cancel", cancelled));
  }

  function cancelled() {
    if (busy) return;
    status.textContent = "";
    draw();
  }

  function confirmRemove() {
    if (busy) return;
    status.textContent = "";
    const keep = action("Keep", cancelled);
    show(
      h("p", {}, "Remove this key from this computer? The key itself still works until you delete it where you got it."),
      h("div", { class: "actions" }, action("Yes, remove", remove, "danger", "remove"), keep),
    );
    keep.focus();
  }

  /** Run one request at a time for this card, and say what happened. */
  async function run(doing, request, done) {
    if (busy) return;
    busy = true;
    status.textContent = doing;
    try {
      const answer = await request();
      busy = false;
      if (alive()) status.textContent = done(answer);
    } catch (problem) {
      busy = false;
      if (!alive()) return;
      const wrong = entry && problem.fields?.value;
      status.textContent = wrong ? "" : problem.message;
      if (wrong) {
        entry.setError(wrong);
        entry.input.focus();
      } else if (OUT_OF_DATE.has(problem.code)) await again();
    }
  }

  async function again() {
    try {
      const now = (await api.keys()).keys.find((other) => other.name === name);
      if (alive() && now) changed(now);
    } catch {
      // The message already on the card says what went wrong.
    }
  }

  function changed(now) {
    key = now;
    result = null;
    draw();
  }

  function save(event) {
    event.preventDefault();
    if (busy) return;
    const typed = entry.input.value.trim();
    entry.setError(null);
    const wrong = !typed
      ? "Paste the key first."
      : name === "logos" && typed.startsWith("pk_")
        ? "This is the publishable key. Medici needs the secret one, which starts with sk_."
        : null;
    if (wrong) {
      entry.setError(wrong);
      entry.input.focus();
      return;
    }
    run(
      "Saving…",
      () => api.saveKey(name, typed),
      (answer) => {
        changed(answer.key);
        return "Key saved. It works now; there is no need to restart.";
      },
    );
  }

  const test = () =>
    run(
      "Testing…",
      () => api.testKey(name),
      (answer) => {
        result = answer.result;
        draw();
        return AFTER_TEST[result] ?? AFTER_TEST.unreachable;
      },
    );

  const remove = () =>
    run(
      "Removing…",
      () => api.deleteKey(name),
      (answer) => {
        changed(answer.key);
        return "Key removed.";
      },
    );

  const create = () =>
    run(
      "Creating…",
      () => api.createKey(name),
      (answer) => {
        changed(answer.key);
        return "Key created. Medici can now remember who asked to be left out.";
      },
    );

  let opened = false;
  draw();
  opened = true;
  return { el, forget, typed: () => Boolean(entry?.input.value) };
}

export function mount(element, { api }) {
  let open = true;
  let cards = [];
  const heading = () => h("h1", { tabindex: "-1" }, "Keys");

  function draw(keys) {
    cards = keys
      .filter(({ name }) => name in CARDS)
      .map((key) => keyCard(key, { api, alive: () => open }));
    element.replaceChildren(
      heading(),
      h(
        "p",
        { class: "lead" },
        "Keys stay on this computer, where only your account can read them. Once saved, a key is never shown again.",
      ),
      h("div", { class: "settings" }, cards.map(({ el }) => el)),
    );
  }

  async function load() {
    element.replaceChildren(heading(), loading("Loading your keys…"));
    try {
      const { keys } = await api.keys();
      if (open) draw(keys);
    } catch (problem) {
      if (!open) return;
      element.replaceChildren(
        heading(),
        problem.code === "not_available"
          ? h(
              "div",
              { class: "notice" },
              h("p", {}, problem.message),
              h("p", {}, "In the demo this is on purpose: it never touches your real keys."),
            )
          : failed(problem.message, load),
      );
    }
  }

  load();
  return {
    unsaved: () => cards.some((card) => card.typed()),
    destroy() {
      open = false;
      for (const card of cards) card.forget();
    },
  };
}
