// The people you saved. Someone gets here only through Save on their card, and leaves when you
// delete them, when they opt out, or 180 days after their page was last checked.

import { daysAgo } from "../app/dates.js";
import { failed, h, link, loading, plural, siteOf } from "../app/dom.js";
import { icon } from "../app/icons.js";

const FILE = "medici-saved-people.json";
const fullDate = (iso) => new Date(iso).toLocaleDateString("en-CA", { dateStyle: "long" });

/** Returns how to give back the memory at once, for when the screen closes before the minute is up. */
function downloadFile(name, content) {
  const url = URL.createObjectURL(new Blob([content], { type: "application/json" }));
  const anchor = h("a", { href: url, download: name, hidden: true });
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  const timer = setTimeout(() => URL.revokeObjectURL(url), 60_000);
  return () => {
    clearTimeout(timer);
    URL.revokeObjectURL(url);
  };
}

/** A button that asks before it deletes. A failure is said beside it and changes nothing. */
function askFirst({ label, name, question, yes, does }) {
  const box = h("div", { class: "removal" });
  const status = h("p", { class: "status", role: "status" });
  const ask = h(
    "button",
    { type: "button", class: "quiet small", "aria-label": name, onclick: confirming },
    icon("remove"),
    label,
  );

  function confirming() {
    const keep = h("button", { type: "button", class: "quiet small", onclick: back }, "Keep");
    const sure = h("button", { type: "button", class: "danger small" }, icon("remove"), yes);
    sure.addEventListener("click", async () => {
      sure.disabled = true;
      status.textContent = "";
      try {
        await does();
      } catch (problem) {
        status.textContent = problem.message;
        sure.disabled = false;
      }
    });
    box.replaceChildren(h("p", {}, question), h("div", { class: "actions" }, sure, keep), status);
    keep.focus();
  }

  function back() {
    status.textContent = "";
    box.replaceChildren(ask);
    ask.focus();
  }

  box.append(ask);
  return box;
}

function savedCard(person, now, remove) {
  const stale = person.stale_since;
  return h(
    "article",
    { class: "card" },
    h("h2", { class: "saved-name" }, person.name),
    h("p", { class: "role" }, `${person.role_text} at ${person.company}`),
    h("blockquote", {}, person.excerpt),
    h(
      "p",
      { class: "sourced" },
      stale
        ? h(
            "span",
            { class: "tag warn" },
            icon("caution"),
            `Page gone, or no longer names them, since ${daysAgo(stale, now)}`,
          )
        : null,
      link(person.source_url, [icon("external"), `Source: ${siteOf(person.source_url)}`]),
    ),
    h(
      "p",
      { class: "muted with-icon" },
      icon("time"),
      `Page last checked ${daysAgo(person.last_verified_at, now)}. ` +
        `Deleted ${fullDate(person.expires_at)} unless checked again.`,
    ),
    h(
      "div",
      { class: "card-foot" },
      askFirst({
        label: "Delete",
        name: `Delete ${person.name}`,
        question: "This deletes them from your saved list. It cannot be undone.",
        yes: "Yes, delete",
        does: remove,
      }),
    ),
  );
}

export function mountSaved(element, { api, now = () => new Date(), download = downloadFile }) {
  let alive = true;
  let people = [];
  let letGo = null;
  const heading = h("h1", { tabindex: "-1" }, "Saved people");
  const news = h("p", { class: "status", role: "status" });

  function done(message) {
    draw();
    news.textContent = message;
    heading.focus();
  }

  async function exportAll() {
    news.textContent = "";
    try {
      const file = `${JSON.stringify(await api.exportSaved(), null, 2)}\n`;
      if (!alive) return;
      letGo?.();
      letGo = download(FILE, file);
      news.textContent = "Exported. The file holds personal details: keep it somewhere private.";
    } catch (problem) {
      news.textContent = problem.message;
    }
  }

  const controls = () =>
    h(
      "div",
      { class: "actions" },
      h("button", { type: "button", class: "quiet", onclick: exportAll }, icon("download"), "Export"),
      askFirst({
        label: "Delete all",
        question: `Delete all ${plural(people.length, "person", "people")}? This cannot be undone.`,
        yes: "Yes, delete all",
        does: async () => {
          await api.deleteAllSaved();
          people = [];
          if (alive) done("Everyone was deleted.");
        },
      }),
    );

  function draw() {
    const cards = people.map((person) =>
      savedCard(person, now(), async () => {
        await api.deleteSaved(person.id);
        people = people.filter((other) => other.id !== person.id);
        if (alive) done("Deleted.");
      }),
    );
    element.replaceChildren(
      h(
        "section",
        { class: "saved-people" },
        h("p", { class: "eyebrow with-icon" }, icon("people"), "Your list"),
        heading,
        h(
          "p",
          { class: "lead" },
          "People you chose to save, kept in Medici's database on this computer. Email guesses are not kept here.",
        ),
        people.length ? controls() : null,
        news,
        people.length
          ? h("div", { class: "cards" }, cards)
          : h(
              "p",
              { class: "muted empty-card" },
              "Nobody saved yet. Open a role, find its contacts, and click Save on a card.",
            ),
        h("h2", { class: "with-icon" }, icon("refresh"), "Checking their pages again"),
        h(
          "p",
          {},
          "Medici does this only when you run it: ",
          h("code", {}, "python -m medici.network"),
          ". A page that still names the person keeps them for another 180 days. Add ",
          h("code", {}, "--schedule"),
          " to see how to run it every week.",
        ),
        h("h2", { class: "with-icon" }, icon("privacy"), "If someone asks to be left out"),
        h(
          "p",
          {},
          "Deleting someone here does not stop Medici suggesting them again. Record it on the ",
          h("a", { href: "#/opt-out" }, "Opt out"),
          " page, which also removes them from this list.",
        ),
      ),
    );
  }

  async function load() {
    element.replaceChildren(loading("Loading your saved people…"));
    try {
      const { saved } = await api.saved();
      people = saved;
      if (alive) draw();
    } catch (problem) {
      if (alive) element.replaceChildren(failed(problem.message, load));
    }
  }

  load();
  return {
    destroy() {
      alive = false;
      letGo?.();
    },
  };
}
