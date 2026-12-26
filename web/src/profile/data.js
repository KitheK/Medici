// What Medici holds about you: counts, download and delete (E15-7).

import { failed, field, h, loading, plural } from "../app/dom.js";
import { icon } from "../app/icons.js";
import { createMarks } from "../app/marks.js";

export const ready = true;

const FILE = "medici-my-data.json";
const WORD = "DELETE";
const MARKS = "medici-"; // Every mark this browser keeps for Medici starts with this.
const DONE = "medici-everything-deleted";

function downloadFile(name, content) {
  const url = URL.createObjectURL(new Blob([content], { type: "application/json" }));
  const anchor = h("a", { href: url, download: name, hidden: true });
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

/** Storage can be blocked. Then there is nothing in it to read or clear. */
function attempt(work, otherwise) {
  try {
    return work();
  } catch {
    return otherwise;
  }
}

function clearMarks(store) {
  const names = Array.from({ length: store.length }, (_, index) => store.key(index));
  for (const name of names) if (name?.startsWith(MARKS)) store.removeItem(name);
}

const stored = (counts, savedRoles) => [
  ["facts", plural(counts.facts, "fact"), "Kept until you delete your facts."],
  ["draft", plural(counts.drafts, "draft"), "Each goes with its role, 14 days after Medici added it."],
  [
    "people",
    plural(counts.saved_people, "saved person", "saved people"),
    "Each goes 180 days after their page was last checked, or when you delete them.",
  ],
  ["saved", plural(savedRoles, "saved role"), "Marked in this browser only. Each mark goes with its role."],
  ["lock", plural(counts.keys, "key"), "Kept until removed on the Keys page. The opt-out key stays. A key set in the terminal is not counted."],
  [
    "privacy",
    plural(counts.opt_outs, "opt-out"),
    "Kept, even when you delete everything. Medici holds a keyed hash, not a name.",
  ],
];

export function mount(
  element,
  {
    api,
    local = () => globalThis.localStorage,
    session = () => globalThis.sessionStorage,
    download = downloadFile,
    reload = () => location.reload(),
  },
) {
  let open = true;
  let busy = false;
  const heading = h("h1", { tabindex: "-1" }, "Your data");
  const news = h("p", { class: "status", role: "status", tabindex: "-1" });
  const counts = h("div");

  /** One request at a time, its outcome said beside the button that started it. */
  async function run(status, doing, request) {
    if (busy) return;
    busy = true;
    status.textContent = doing;
    try {
      await request();
    } catch (problem) {
      if (open) status.textContent = problem.message;
    } finally {
      busy = false;
    }
  }

  async function count() {
    counts.replaceChildren(loading("Counting what is stored…"));
    try {
      const summary = await api.dataSummary();
      const savedRoles = attempt(() => createMarks(local()).count("saved"), 0);
      if (!open) return;
      counts.replaceChildren(
        h(
          "ul",
          { class: "stored" },
          stored(summary, savedRoles).map(([shape, amount, stays]) =>
            h("li", {}, icon(shape), h("strong", {}, amount), h("span", { class: "muted" }, stays)),
          ),
        ),
      );
    } catch (problem) {
      if (open) counts.replaceChildren(failed(problem.message, count));
    }
  }

  function downloadPart() {
    const status = h("p", { class: "status", role: "status" });
    const get = () =>
      run(status, "Preparing the file…", async () => {
        const data = await api.exportData();
        if (!open) return;
        download(FILE, `${JSON.stringify(data, null, 2)}\n`);
        status.textContent = "Downloaded. The file holds personal details: keep it somewhere private.";
      });
    return h(
      "section",
      { class: "panel" },
      h("h2", {}, "Download"),
      h("p", {}, "One file with your facts, preferences, drafts and saved people. It never holds a key."),
      h(
        "p",
        { class: "with-icon caution" },
        icon("caution"),
        "It holds other people's details too: the people you saved, and anyone a draft names. Do not share it.",
      ),
      h(
        "div",
        { class: "actions" },
        h("button", { type: "button", class: "quiet", onclick: get }, icon("download"), "Download my data"),
      ),
      status,
    );
  }

  function factsPart() {
    const status = h("p", { class: "status", role: "status" });
    const box = h("div", { class: "removal" });
    const ask = h(
      "button",
      { type: "button", class: "quiet", onclick: confirming },
      icon("remove"),
      "Delete my facts",
    );
    const back = () => {
      if (busy) return;
      status.textContent = "";
      box.replaceChildren(ask);
      ask.focus();
    };
    function confirming() {
      if (busy) return;
      const keep = h("button", { type: "button", class: "quiet small", onclick: back }, "Keep");
      const sure = h(
        "button",
        { type: "button", class: "danger small", onclick: remove },
        icon("remove"),
        "Yes, delete my facts",
      );
      box.replaceChildren(
        h("p", {}, "Delete your facts? This cannot be undone."),
        h("div", { class: "actions" }, sure, keep),
      );
      keep.focus();
    }
    const remove = () =>
      run(status, "Deleting…", async () => {
        await api.deleteData("facts");
        if (!open) return;
        status.textContent = "";
        box.replaceChildren(ask);
        news.textContent = "Your facts were deleted.";
        news.focus();
        await count();
      });
    box.append(ask);
    return h(
      "section",
      { class: "panel" },
      h("h2", {}, "Delete my facts"),
      h(
        "p",
        {},
        "Your name, contact details, education, experience, projects and skills. Your preferences, drafts, saved people and keys stay.",
      ),
      box,
      status,
    );
  }

  function everythingPart() {
    const status = h("p", { class: "status", role: "status" });
    const word = field({
      label: `Type ${WORD} to confirm`,
      autocomplete: "off",
      autocapitalize: "characters",
      spellcheck: "false",
    });
    const remove = (event) => {
      event.preventDefault();
      if (busy) return;
      word.setError(null);
      if (word.input.value.trim() !== WORD) {
        word.setError(`Type ${WORD} in capital letters first. Nothing was deleted.`);
        word.input.focus();
        return;
      }
      run(status, "Deleting…", async () => {
        try {
          await api.deleteData("everything");
        } catch (problem) {
          if (problem.code !== "partly_deleted") throw problem;
          await count(); // Most of it is gone, so what is listed above is out of date.
          throw new Error(`${problem.message} The marks in this browser are still here too.`);
        }
        attempt(() => clearMarks(local()));
        attempt(() => session().setItem(DONE, "yes"));
        // The rest of the page still holds the old marks in memory, and would write them back.
        reload();
      });
    };
    return h(
      "section",
      { class: "panel" },
      h("h2", {}, "Delete everything"),
      h(
        "p",
        {},
        "Facts, preferences, drafts, saved people, keys saved here, your choice of AI service, company logos, and the marks in this browser. This cannot be undone.",
      ),
      h(
        "p",
        { class: "with-icon" },
        icon("privacy"),
        "Opt-outs and their key stay. Deleting them would make Medici forget who asked to be left out, and suggest them again.",
      ),
      h(
        "p",
        { class: "muted" },
        "Open roles stay, with the people found for them. Each goes 14 days after Medici added the role.",
      ),
      h("p", { class: "muted" }, "A key set in the terminal is not Medici's to delete. Remove it there."),
      h(
        "form",
        { class: "key-form", novalidate: true, onsubmit: (event) => event.preventDefault() },
        word.row,
        h(
          "div",
          { class: "actions" },
          h(
            "button",
            { type: "submit", class: "danger", onclick: remove },
            icon("remove"),
            "Delete everything",
          ),
        ),
      ),
      status,
    );
  }

  element.replaceChildren(
    heading,
    h("p", { class: "lead" }, "What Medici holds, on this computer."),
    news,
    h("section", { class: "settings" }, h("h2", {}, "What is stored"), counts),
    h("div", { class: "settings" }, downloadPart(), factsPart(), everythingPart()),
  );
  attempt(() => {
    if (!session().getItem(DONE)) return;
    session().removeItem(DONE);
    news.textContent = "Everything was deleted. Opt-outs and their key stay.";
  });
  count();
  return {
    unsaved: () => false,
    destroy() {
      open = false;
    },
  };
}
