// Which AI service Medici uses: one to write and read, one to search the web (E17-4).

import { field, h } from "../app/dom.js";
import { icon } from "../app/icons.js";

const NONE = "none"; // A select holds text, so "no web search" needs a word.
const OTHERS = {
  local: "A model on this computer",
  unknown: "a name Medici does not know. Correct it there",
};
const NO_SEARCH = "None: read the company's own site only";

/** What the key of `name` is used for now, in the order it is said. */
export const usesOf = (chosen, name) => [
  ...(chosen.writing === name ? ["writing and reading"] : []),
  ...(chosen.search === name ? ["web search"] : []),
];

/** What stops while a chosen service has no key. */
export const stopsWithout = (uses) =>
  uses.includes("writing and reading") ? "finding people, writing emails and making resumes" : "finding people";

/**
 * `first` is the answer of `api.providers()`. `goTo` opens the card of a key, and `changed` is told
 * of a new choice. Returns the element, and ways to focus it, tell it of a key, and ask it things.
 */
export function servicePart(first, { api, alive, goTo, changed }) {
  let chosen = first;
  let busy = false;
  let controls = null; // { writing, search, box, agree, save }
  const status = h("p", { class: "status", role: "status" });
  const body = h("div", { class: "service-body" });
  const notes = h("div", { class: "service-notes", role: "status" });
  const el = h(
    "section",
    { class: "panel service" },
    h("h2", { tabindex: "-1" }, "Which AI service Medici uses"),
    h("p", {}, "Each service needs its own key, below. Medici never moves to another one by itself."),
    body,
    status,
    notes,
  );

  const find = (name) => chosen.providers.find((provider) => provider.name === name);
  const labelOf = (name) => (name === null ? NO_SEARCH : (find(name)?.label ?? OTHERS[name] ?? OTHERS.unknown));
  const needsYes = (name) => Boolean(find(name)?.agreement && !find(name).agreed);
  const picked = () => ({
    writing: controls?.writing?.input.value ?? chosen.writing,
    search: controls?.search ? (controls.search.input.value === NONE ? null : controls.search.input.value) : chosen.search,
  });

  /** The note on a service, with its box, when the one picked has one that was not accepted yet. */
  function drawAgreement() {
    const { writing } = picked();
    controls.agree = null;
    controls.box.replaceChildren();
    if (!needsYes(writing)) return;
    controls.agree = field({ label: "I have read this and I agree.", type: "checkbox" });
    controls.box.replaceChildren(
      h(
        "div",
        { class: "notice service-note" },
        h("p", { class: "with-icon caution" }, icon("caution"), h("strong", {}, `Before you use ${labelOf(writing)}`)),
        h("p", {}, find(writing).agreement),
        controls.agree.row,
      ),
    );
  }

  function form(label, ...parts) {
    controls.save = label && h("button", { type: "submit", class: "main small", onclick: save }, label);
    return h(
      "form",
      { class: "service-form", novalidate: true, onsubmit: (event) => event.preventDefault() },
      parts,
      controls.save && h("div", { class: "actions" }, controls.save),
    );
  }

  function draw() {
    controls = { box: h("div", { "aria-live": "polite" }) };
    if (chosen.from === "terminal") drawLocked();
    else drawChoices();
    drawAgreement();
    drawNotes();
  }

  function drawChoices() {
    const picker = (label, hint, value, options, after) =>
      field({
        label,
        hint,
        value,
        options,
        onchange: () => {
          if (!busy) status.textContent = "Not saved yet.";
          after?.();
        },
      });
    const named = (providers) => providers.map(({ name, label }) => [name, label]);
    controls.writing = picker(
      "For writing and reading",
      "Reads postings, company pages and a resume you upload. Writes emails and resumes.",
      chosen.writing,
      named(chosen.providers),
      drawAgreement,
    );
    controls.search = picker(
      "For web search",
      "Finds people on public pages. Gemini is not offered here: Google does not allow its search results to be kept.",
      chosen.search ?? NONE,
      [...named(chosen.providers.filter((provider) => provider.can_search)), [NONE, NO_SEARCH]],
    );
    body.replaceChildren(form("Save choice", controls.writing.row, controls.box, controls.search.row));
  }

  function drawLocked() {
    const line = (label, name) => h("li", {}, h("span", { class: "muted" }, `${label}: `), h("strong", {}, labelOf(name)));
    body.replaceChildren(
      h("p", { class: "key-tags" }, h("span", { class: "tag good with-icon" }, icon("lock"), "Set in the terminal")),
      h("ul", { class: "service-set" }, line("For writing and reading", chosen.writing), line("For web search", chosen.search)),
      h(
        "p",
        {},
        "To change this, change MEDICI_MODEL_PROVIDER or MEDICI_SEARCH_PROVIDER in the terminal and start Medici again.",
      ),
      form(needsYes(chosen.writing) ? "Accept" : null, controls.box),
    );
  }

  /** What the choice in use cannot do. A choice that is not saved yet changes nothing here. */
  function drawNotes() {
    const lacking = chosen.providers.filter(({ name, key }) => key !== "set" && usesOf(chosen, name).length);
    notes.replaceChildren(
      ...lacking.map(({ name, label }) => {
        const uses = usesOf(chosen, name);
        return h(
          "div",
          { class: "notice" },
          h(
            "p",
            { class: "with-icon caution" },
            icon("caution"),
            `${label} is chosen for ${uses.join(" and for ")}, but it has no key. Until it has one, ${stopsWithout(uses)} will not work.`,
          ),
          h("button", { type: "button", class: "quiet small", onclick: () => goTo(name) }, `Add the ${label} key`),
        );
      }),
      ...(chosen.search === null
        ? [
            h(
              "p",
              { class: "with-icon muted" },
              icon("info"),
              "No web search is chosen. Medici reads the company's own site only, so it finds nobody for a role that gives no company website.",
            ),
          ]
        : []),
    );
  }

  async function save(event) {
    event.preventDefault();
    if (busy) return;
    const { writing, search } = picked();
    const { agree } = controls;
    agree?.setError(null);
    if (agree && !agree.input.checked) {
      status.textContent = "";
      agree.setError("Tick this first, or choose another service. Nothing was saved.");
      agree.input.focus();
      return;
    }
    busy = true;
    status.textContent = "Saving…";
    try {
      const sent = search === "unknown" ? null : search;
      const answer = await api.saveProviders(writing, sent, agree ? [writing] : []);
      busy = false;
      if (!alive()) return;
      const later = picked(); // It may have been changed while the save was on its way.
      const same = later.writing === writing && later.search === search;
      chosen = answer;
      changed(answer);
      if (same) draw();
      else drawNotes();
      status.textContent = same ? "Saved. It is used from now on, with no restart." : "Not saved yet.";
      if (same) (controls.save ?? el.childNodes[0]).focus();
    } catch (problem) {
      busy = false;
      if (alive()) status.textContent = `Not saved. ${problem.message}`;
    }
  }

  draw();
  return {
    el,
    chosen: () => chosen,
    unsaved: () => {
      const { writing, search } = picked();
      return writing !== chosen.writing || search !== chosen.search;
    },
    /** A key was added or removed on its card. */
    keyChanged({ name, state }) {
      const provider = find(name);
      if (!provider) return;
      provider.key = state;
      drawNotes();
    },
    focus: (which) => (controls[which]?.input ?? controls.agree?.input ?? el.childNodes[0]).focus(),
  };
}
