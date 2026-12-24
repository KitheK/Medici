// What every section of the profile shares: a form that saves alone, its fields, and lists whose
// items can be added, moved and removed with Undo.
//
// A "part" is a piece of the form: { el, read, mark, saved, refresh, find, clear }. `read` gives its
// value, `mark` remembers which items that value holds, `saved` forgets what was removed, `refresh`
// brings names and counts up to date, `find` gives the field at a path such as ["0", "degree"], and
// `clear` takes away the errors.

import { failed, field, h, loading } from "../app/dom.js";
import { icon } from "../app/icons.js";

const split = (text, separator) =>
  text
    .split(separator)
    .map((piece) => piece.trim())
    .filter(Boolean);
export const byLine = { read: (text) => split(text, "\n"), join: "\n", rows: 3, hint: "One per line." };
export const byComma = {
  read: (text) => split(text, /[\n,]/),
  join: ", ",
  rows: 2,
  hint: "Separate with commas.",
};

// Roughly what fits on one line of the resume, in its small type.
const LINE = 105;
export function lengthHint(text) {
  const count = text.trim().length;
  const said = `${count} ${count === 1 ? "character" : "characters"}`;
  if (count > LINE * 2) return `${said}. Too long for two resume lines: try to shorten it.`;
  return count > LINE ? `${said}. Too long for one resume line: it will take about two.` : said;
}

const isBlank = (value) =>
  typeof value === "object" ? Object.values(value).every(isBlank) : value === "" || value === false;

const quiet = (label, name, onclick) =>
  h("button", { type: "button", class: "quiet small", "aria-label": name, onclick }, label);

/**
 * A list. `make(entry, { split })` returns a part for one item, with `first`, the input to begin in.
 * `nameOf(item, n)` says which item a button is for. `compact` is for short texts: small buttons,
 * and an empty one is left out.
 */
function createList({ entries, make, add, nameOf, changed, say, label, hint, compact, max = Infinity }) {
  let slots = [];
  let marked = [];
  const rows = h("ul", { class: compact ? "points" : "items" });
  const error = h("p", { class: "field-error", hidden: true });
  const more = h(
    "button",
    { type: "button", class: compact ? "quiet small with-icon" : "quiet with-icon", onclick: addOne },
    icon("plus"),
    add,
  );
  const el = h(
    "div",
    { class: compact ? "list wide" : "list", ...(label ? { role: "group", "aria-label": label } : {}) },
    label ? h("p", { class: "list-label" }, label) : null,
    hint ? h("p", { class: "hint" }, hint) : null,
    rows,
    error,
    more,
  );
  const live = () => slots.filter((slot) => !slot.gone);
  const name = (slot) => nameOf(slot.item, live().indexOf(slot) + 1);
  const draw = () => rows.replaceChildren(...slots.map((slot) => slot.gone ?? slot.row));

  function slotFor(entry) {
    const slot = { gone: null };
    slot.item = make(entry, { split: (pieces) => splitInto(slot, pieces) });
    slot.up = quiet(compact ? "↑" : "Move up", null, () => move(slot, -1));
    slot.down = quiet(compact ? "↓" : "Move down", null, () => move(slot, 1));
    slot.remove = quiet("Remove", null, () => remove(slot));
    slot.title = compact ? null : h("h2", {});
    const tools = h("div", { class: "item-tools" }, slot.up, slot.down, slot.remove);
    slot.row = compact
      ? h("li", { class: "point" }, slot.item.el, tools)
      : h("li", { class: "item" }, h("div", { class: "item-head" }, slot.title, tools), slot.item.el);
    return slot;
  }

  function addOne() {
    const slot = slotFor(undefined);
    slots.push(slot);
    draw();
    changed();
    slot.item.first.focus();
  }

  /** Several lines typed or pasted into one item become items of their own. */
  function splitInto(slot, pieces) {
    const made = pieces.map(slotFor);
    slots.splice(slots.indexOf(slot) + 1, 0, ...made);
    draw();
    made.at(-1).item.first.focus();
  }

  function move(slot, by) {
    const shown = live();
    const other = shown[shown.indexOf(slot) + by];
    if (!other) return;
    const [a, b] = [slots.indexOf(slot), slots.indexOf(other)];
    [slots[a], slots[b]] = [other, slot];
    draw();
    changed();
    say(`Moved ${name(slot)}. It is now ${live().indexOf(slot) + 1} of ${shown.length}.`);
    // At the end of the list this button is off, so the focus goes to its neighbour.
    const [same, opposite] = by < 0 ? [slot.up, slot.down] : [slot.down, slot.up];
    (same.disabled ? opposite : same).focus();
  }

  function remove(slot) {
    if (isBlank(slot.item.read())) {
      slots = slots.filter((one) => one !== slot);
      draw();
      changed();
      more.focus();
      return;
    }
    const called = name(slot);
    const undo = quiet("Undo", `Undo removing ${called}`, () => {
      slot.gone = null;
      draw();
      changed();
      say(`${name(slot)} is back.`);
      slot.remove.focus();
    });
    slot.gone = h("li", { class: "gone" }, h("span", {}, `Removed ${called}.`), undo);
    draw();
    changed();
    undo.focus();
  }

  slots = (entries ?? []).map(slotFor);
  draw();
  const setError = (message) => {
    error.textContent = message ?? "";
    error.hidden = !message;
  };
  const kept = () => live().filter((slot) => !compact || slot.item.read() !== "");
  return {
    el,
    read: () => kept().map((slot) => slot.item.read()),
    mark() {
      marked = kept();
      marked.forEach((slot) => slot.item.mark());
    },
    saved() {
      // Something removed while the save was on its way was still in it, so it can still come back.
      const done = slots.filter((slot) => slot.gone && !marked.includes(slot));
      done.forEach((slot) => slot.gone.remove()); // no redraw: that would take focus from a field
      slots = slots.filter((slot) => !done.includes(slot));
      slots.forEach((slot) => slot.item.saved());
    },
    refresh() {
      const shown = live();
      shown.forEach((slot, n) => {
        const called = name(slot);
        slot.title?.replaceChildren(called);
        slot.up.setAttribute("aria-label", `Move up ${called}`);
        slot.down.setAttribute("aria-label", `Move down ${called}`);
        slot.remove.setAttribute("aria-label", `Remove ${called}`);
        slot.up.disabled = n === 0;
        slot.down.disabled = n === shown.length - 1;
        slot.item.refresh(n + 1);
      });
      more.hidden = shown.length >= max;
    },
    find([index, ...rest]) {
      if (index === undefined) {
        return { input: more.hidden ? live().at(-1).item.first : more, setError };
      }
      const slot = marked[index];
      return slot && !slot.gone ? slot.item.find(rest) : null;
    },
    clear() {
      setError(null);
      slots.forEach((slot) => slot.item.clear());
    },
  };
}

const still = { mark() {}, saved() {}, refresh() {} };

function inputPart({ key, read, join, wide, unless, ...props }, value, { changed }) {
  const check = props.type === "checkbox";
  const made = field({ value: read ? (value ?? []).join(join) : value, oninput: changed, ...props });
  if (check) made.input.checked = Boolean(value);
  if (wide || read) made.row.classList.add("wide");
  return {
    ...still,
    el: made.row,
    input: made.input,
    read: () => (check ? made.input.checked : (read ?? ((text) => text.trim()))(made.input.value)),
    find: () => made,
    clear: () => made.setError(null),
  };
}

/** A list of short texts, such as the points of a job. `lengths` shows how long each one is. */
function textList({ one, lengths, field: props, ...rest }, entries, context) {
  return createList({
    ...rest,
    ...context,
    entries,
    compact: true,
    nameOf: (_item, n) => `${one.toLowerCase()} ${n}${context.of ? ` of ${context.of()}` : ""}`,
    make(value, { split: splitInto }) {
      const made = field({ label: one, value, hint: lengths ? lengthHint(value ?? "") : null, ...props });
      const [name, , count] = made.row.childNodes;
      made.input.addEventListener("input", () => {
        const [first, ...others] = made.input.value.split("\n");
        if (others.length) {
          made.input.value = first;
          splitInto(others.filter((text, n) => text.trim() || n === others.length - 1));
        }
        context.changed();
      });
      return {
        ...still,
        el: made.row,
        first: made.input,
        read: () => made.input.value.trim(),
        refresh(n) {
          name.textContent = `${one} ${n}`;
          if (!lengths) return;
          count.textContent = lengthHint(made.input.value);
          count.classList.toggle("caution", made.input.value.trim().length > LINE * 2);
        },
        find: () => made,
        clear: () => made.setError(null),
      };
    },
  });
}

/**
 * Named fields side by side. A field with `unless: "other"` is off, and saved as empty, while the
 * tick box `other` is on.
 */
export function fieldsPart(specs, entry, context) {
  const parts = Object.fromEntries(
    specs.map((spec) => [
      spec.key,
      spec.list
        ? textList(spec.list, entry?.[spec.key], context)
        : inputPart(spec, entry?.[spec.key], context),
    ]),
  );
  const each = Object.values(parts);
  const off = ({ unless }) => Boolean(unless) && parts[unless].read();
  return {
    el: h("div", { class: "grid" }, each.map((part) => part.el)),
    first: each[0].input,
    read: () =>
      Object.fromEntries(specs.map((spec) => [spec.key, off(spec) ? "" : parts[spec.key].read()])),
    mark: () => each.forEach((part) => part.mark()),
    saved: () => each.forEach((part) => part.saved()),
    refresh() {
      for (const spec of specs) if (spec.unless) parts[spec.key].input.disabled = off(spec);
      each.forEach((part) => part.refresh());
    },
    find: ([key, ...rest]) => (key ? parts[key]?.find(rest) : { input: each[0].input }),
    clear: () => each.forEach((part) => part.clear()),
  };
}

/** A section that is one list of schools, jobs or projects. */
export const listPart =
  ({ one, add, fields }) =>
  (entries, context) =>
    createList({
      ...context,
      entries,
      add,
      nameOf: (item, n) => item.first.value.trim() || `${one} ${n}`,
      make(entry) {
        const part = fieldsPart(fields, entry, {
          ...context,
          of: () => part.first.value.trim() || `this ${one.toLowerCase()}`,
        });
        return part;
      },
    });

/**
 * One section of the profile with its own Save. `build(value, { changed, say })` returns its part.
 * `field` is the field a link on the overview asked for. Returns `unsaved()` for the router.
 */
export function mountSection(element, { api, field: wanted }, { key, title, lead, save: label, build }) {
  let alive = true;
  let saving = false;
  let version = 0;
  let part = null;
  let baseline = "";
  const body = h("div", { class: "profile-body" });
  const status = h("p", { class: "status", role: "status" });
  const spoken = h("p", { class: "visually-hidden", "aria-live": "polite" });
  const notes = h("div", { class: "notes" });
  const now = () => JSON.stringify(part.read());
  const unsaved = () => part !== null && now() !== baseline;

  function changed() {
    part.refresh();
    if (!saving) status.textContent = unsaved() ? "Not saved yet." : "";
  }

  function show(profile) {
    version = profile.version;
    part = build(profile[key], {
      changed,
      say(text) {
        spoken.textContent = text;
      },
    });
    part.refresh();
    part.mark();
    baseline = now();
    status.textContent = "";
    notes.replaceChildren();
    body.replaceChildren(
      h(
        "form",
        { class: "profile-form", novalidate: true, onsubmit: (event) => event.preventDefault() },
        part.el,
        notes,
        h("div", { class: "save-bar" }, h("button", { type: "submit", class: "main", onclick: save }, label), status),
        spoken,
      ),
    );
  }

  async function save(event) {
    event?.preventDefault();
    if (saving) return;
    saving = true;
    part.clear();
    notes.replaceChildren();
    status.textContent = "Saving…";
    part.mark();
    const value = part.read();
    try {
      const answer = await api.saveProfile(key, version, value);
      if (!alive) return;
      version = answer.version;
      baseline = JSON.stringify(value);
      part.saved();
      status.textContent = unsaved() ? "Saved, except what you changed since." : "Saved.";
    } catch (problem) {
      if (!alive) return;
      if (problem.code === "changed_elsewhere") changedElsewhere();
      else refused(problem);
    } finally {
      saving = false;
    }
  }

  function refused(problem) {
    let first = null;
    const others = [];
    for (const [path, text] of Object.entries(problem.fields ?? {})) {
      const [section, ...rest] = path.split(".");
      const found = section === key ? part.find(rest) : null;
      if (found?.setError) {
        found.setError(text);
        first ??= found.input;
      } else others.push(text);
    }
    status.textContent = `Not saved. ${problem.message}`;
    if (others.length) {
      notes.replaceChildren(
        h("div", { class: "notice problem", role: "alert" }, others.map((text) => h("p", {}, text))),
      );
    }
    first?.focus();
  }

  function changedElsewhere() {
    status.textContent = "Not saved.";
    const trouble = h("p", { class: "field-error", role: "alert", hidden: true });
    const withLatest = (use) => async () => {
      if (saving) return;
      try {
        const latest = await api.profile();
        if (alive) await use(latest);
      } catch (problem) {
        trouble.textContent = problem.message;
        trouble.hidden = false;
      }
    };
    const keep = withLatest((latest) => {
      version = latest.version;
      return save();
    });
    const discard = withLatest((latest) => {
      show(latest);
      status.textContent = "This is what was saved.";
      element.querySelector?.("h1")?.focus();
    });
    notes.replaceChildren(
      h(
        "div",
        { class: "notice problem", role: "alert" },
        h("p", {}, "Your profile was saved in another tab first. What you typed is still here, but it is not saved."),
        h("p", {}, "You can save it now, in place of what this section holds, or let it go."),
        h(
          "div",
          { class: "actions" },
          h("button", { type: "button", class: "quiet small", onclick: keep }, "Save what is here"),
          h("button", { type: "button", class: "quiet small", onclick: discard }, "Discard it and show what was saved"),
        ),
        trouble,
      ),
    );
  }

  async function load() {
    body.replaceChildren(loading("Loading your profile…"));
    let profile;
    try {
      profile = await api.profile();
    } catch (problem) {
      if (alive) body.replaceChildren(failed(problem.message, load));
      return;
    }
    if (!alive) return;
    show(profile);
    if (wanted === undefined) return;
    // An item that is not there yet: begin at the button that adds one.
    const asked = part.find(wanted ? wanted.split(".") : []) ?? part.find([]);
    asked.input.focus();
  }

  // The heading stays in place while the rest loads: the router has moved the focus to it.
  element.replaceChildren(h("h1", { tabindex: "-1" }, title), h("p", { class: "lead" }, lead), body);
  load();
  return {
    unsaved,
    destroy() {
      alive = false;
    },
  };
}
