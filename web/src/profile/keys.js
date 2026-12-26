// Choose the AI service, and add, replace, test and remove keys (E15-7, E17-4). A key never stays in
// the page after it is saved.

import { failed, field, h, link, loading } from "../app/dom.js";
import { icon } from "../app/icons.js";
import { servicePart, stopsWithout, usesOf } from "./service.js";

export const ready = true;

const WITHOUT_A_SERVICE =
  "Without it, Medici can use another service you have a key for. With no key at all, you can still browse and add roles, track applications, and see drafts and people you already have.";

/** What each key is for, in the user's words. `variable` is its name in the terminal. */
const CARDS = {
  anthropic: {
    title: "Anthropic key",
    variable: "ANTHROPIC_API_KEY",
    purpose: "For writing and reading, and for web search.",
    without: WITHOUT_A_SERVICE,
    where: ["Make one in the ", ["https://platform.claude.com/settings/keys", "Claude Console"], "."],
    cost: "You pay Anthropic for what Medici uses. Its site lists the prices.",
  },
  openai: {
    title: "OpenAI key",
    variable: "OPENAI_API_KEY",
    purpose: "For writing and reading, and for web search.",
    without: WITHOUT_A_SERVICE,
    where: ["Make one on the ", ["https://platform.openai.com/api-keys", "OpenAI Platform"], "."],
    cost: "You pay OpenAI for what Medici uses. Its site lists the prices.",
  },
  gemini: {
    title: "Gemini key",
    variable: "GEMINI_API_KEY",
    purpose: "For writing and reading. Medici does not search the web with it.",
    without: WITHOUT_A_SERVICE,
    where: ["Make one in ", ["https://aistudio.google.com/api-keys", "Google AI Studio"], "."],
    cost: "Use a project with billing on. You pay Google for what Medici uses. Its site lists the prices.",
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

const USE_TAGS = {
  "writing and reading": ["accent", "write", "Used for writing and reading"],
  "web search": ["accent", "search", "Used for web search"],
};

/** `chosen` gives the choice of service now, and `told` hears of every change to this key. */
function keyCard(first, { api, alive, chosen, told }) {
  const { name } = first;
  const words = CARDS[name];
  let key = first;
  let result = null; // The last test's answer. It lives only in this page.
  let entry = null; // The field a key is typed in, while there is one.
  let busy = false;

  const service = () => chosen().providers.find((provider) => provider.name === name);
  const uses = () => usesOf(chosen(), name);
  const tags = h("p", { class: "key-tags" });
  const heading = h("h2", { tabindex: "-1" }, words.title);
  const note = h("p", { hidden: true });
  const controls = h("div", { class: "key-controls" });
  const status = h("p", { class: "status", role: "status" });
  const el = h(
    "section",
    { class: "panel key-card" },
    h("div", { class: "key-head" }, heading, tags),
    h("p", {}, words.purpose),
    h("p", {}, words.without),
    h(
      "p",
      { class: "muted" },
      words.where.map((part) => (Array.isArray(part) ? link(...part) : part)),
      ` ${words.cost}`,
      service() ? ` Medici's usual model for it is ${service().model}.` : null,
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
    controls.replaceChildren(...items.filter(Boolean));
    const now = document.activeElement;
    if (busy || !opened || (now?.isConnected && now !== document.body)) return;
    (entry?.input ?? controls.querySelector?.("button") ?? null)?.focus();
  }

  function drawTags() {
    const shown = STATES[key.state];
    tags.replaceChildren(
      ...uses().map((use) => tag(USE_TAGS[use])),
      tag(Array.isArray(shown) ? shown : shown[key.from]),
      ...(RESULTS[result] ? [tag(RESULTS[result])] : []),
    );
  }

  function draw() {
    forget();
    const { state, from } = key;
    drawTags();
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
    const used = uses();
    show(
      used.length
        ? h(
            "p",
            { class: "with-icon caution" },
            icon("caution"),
            `Medici uses this key for ${used.join(" and for ")}. Without it, ${stopsWithout(used)} will not work until you add a key or choose another service.`,
          )
        : null,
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
    told(now);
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
        return service() && !uses().length
          ? `Key saved. To use it, choose ${service().label} at the top of this page.`
          : "Key saved. It works now; there is no need to restart.";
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
        const used = answer.key.state === "set" ? [] : uses();
        return used.length
          ? `Key removed. Until you add one or choose another service, ${stopsWithout(used)} will not work.`
          : "Key removed.";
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
  return {
    el,
    name,
    forget,
    typed: () => Boolean(entry?.input.value),
    choiceChanged: drawTags,
    focus() {
      el.scrollIntoView({ block: "center" });
      (entry?.input ?? heading).focus({ preventScroll: true });
    },
  };
}

/** `field` is the key, or the part of the choice, that a link asked for. */
export function mount(element, { api, field: wanted }) {
  let open = true;
  let cards = [];
  let service = null;
  const heading = () => h("h1", { tabindex: "-1" }, "Keys");

  const goTo = (name) => cards.find((card) => card.name === name)?.focus();

  function draw(keys, providers) {
    const alive = () => open;
    service = servicePart(providers, {
      api,
      alive,
      goTo,
      changed: () => cards.forEach((card) => card.choiceChanged()),
    });
    cards = keys
      .filter(({ name }) => name in CARDS)
      .map((key) => keyCard(key, { api, alive, chosen: service.chosen, told: service.keyChanged }));
    element.replaceChildren(
      heading(),
      h(
        "p",
        { class: "lead" },
        "Keys stay on this computer, where only your account can read them. Once saved, a key is never shown again.",
      ),
      h("div", { class: "settings" }, service.el, cards.map(({ el }) => el)),
    );
    if (wanted === "writing" || wanted === "search") service.focus(wanted);
    else if (wanted) goTo(wanted);
    wanted = undefined;
  }

  async function load() {
    element.replaceChildren(heading(), loading("Loading your keys…"));
    try {
      const [{ keys }, providers] = await Promise.all([api.keys(), api.providers()]);
      if (open) draw(keys, providers);
    } catch (problem) {
      if (!open) return;
      element.replaceChildren(heading(), failed(problem.message, load));
    }
  }

  load();
  return {
    unsaved: () => Boolean(service?.unsaved()) || cards.some((card) => card.typed()),
    destroy() {
      open = false;
      for (const card of cards) card.forget();
    },
  };
}
