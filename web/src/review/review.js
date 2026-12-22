// One listing: its contacts, then the drafts.

import { daysLeft, postedOrAdded } from "../app/dates.js";
import { failed, h, link, loading, wait } from "../app/dom.js";
import { createMarks } from "../app/marks.js";
import { companyMonogram } from "../app/monogram.js";
import { mountMindMap } from "../map/index.js";
import { personCard } from "./card.js";

const importEditor = async () => (await import("../editor/index.js")).mountEditor;

function toggle(label, onLabel, isOn, flip) {
  const control = h("button", { type: "button", class: "quiet small" });
  const draw = () => {
    const on = isOn();
    control.textContent = on ? onLabel : label;
    control.setAttribute("aria-pressed", on ? "true" : "false");
  };
  control.addEventListener("click", () => {
    flip();
    draw();
  });
  draw();
  return control;
}

function listingHead(listing, now, { marks, onMark }) {
  const mark = (kind) => () => {
    marks.toggle(kind, listing.id);
    onMark?.(kind, listing.id);
  };
  return h(
    "header",
    { class: "listing-head" },
    h(
      "div",
      { class: "listing-title" },
      companyMonogram(listing.company, { size: "md" }),
      h(
        "div",
        {},
        h("h1", { tabindex: "-1" }, listing.title),
        h("p", { class: "lead" }, [listing.company, ...listing.locations].join(" \u00b7 ")),
      ),
    ),
    h(
      "p",
      { class: "facts-line" },
      h("span", {}, postedOrAdded(listing, now)),
      h("span", { class: listing.days_left <= 2 ? "urgent" : "" }, daysLeft(listing.days_left)),
      link(listing.url, "Original posting"),
    ),
    h(
      "div",
      { class: "actions" },
      toggle("Save", "Saved", () => marks.has("saved", listing.id), mark("saved")),
      toggle(
        "Mark as applied",
        "Applied",
        () => marks.has("applied", listing.id),
        mark("applied"),
      ),
    ),
    listing.description
      ? h(
          "details",
          { class: "description" },
          h("summary", {}, "Job description"),
          h("p", { class: "prose" }, listing.description),
        )
      : null,
  );
}

export function mountListing(
  element,
  {
    api,
    id,
    now = () => new Date(),
    poll = () => wait(3000),
    copy = (text) => navigator.clipboard.writeText(text),
    loadEditor = importEditor,
    marks = createMarks(),
    onMark,
  },
) {
  let alive = true;
  let people = [];
  let editor = null;
  let mountEditor = null;

  const back = h("p", { class: "back" }, h("a", { href: "#/" }, "All listings"));
  let listing = null;
  const map = h("details", { class: "map", hidden: true });
  const news = h("div", { role: "status" });
  const cards = h("div", { class: "cards" });
  const find = h("button", { type: "button", onclick: research });
  const drafts = h("section", { class: "drafts", "aria-label": "Drafts", tabindex: "-1" });

  function findButton({ busy = false, searched = people.length > 0 } = {}) {
    find.disabled = busy;
    find.textContent = busy ? "Looking…" : searched ? "Look again" : "Find contacts";
    find.setAttribute("class", people.length ? "quiet" : "main");
  }

  function drawPeople(noteFor = null, note = "") {
    const made = people.map((person) => [
      person.id,
      personCard(person, actionsFor(person), { note: person.id === noteFor ? note : "" }),
    ]);
    cards.replaceChildren(...made.map(([, card]) => card.el));
    drawMap();
    made.find(([personId]) => personId === noteFor)?.[1].focus();
  }

  function drawMap() {
    map.hidden = people.length === 0;
    if (map.hidden || !listing) return;
    const graph = h("div", {});
    map.replaceChildren(h("summary", {}, "Map of who is who"), graph);
    mountMindMap(graph, { listing, people });
  }

  function actionsFor(person) {
    return {
      copy: async (address) => {
        try {
          await copy(address);
        } catch {
          throw new Error("Your browser did not allow copying. Select the address instead.");
        }
      },
      mark: async (status) => {
        const { person: next } = await api.markGuess(person.id, status);
        people = people.map((other) => (other.id === next.id ? next : other));
        const tryNext = status === "wrong" && next.email;
        drawPeople(next.id, tryNext ? "Marked as wrong. Try this one next." : "");
      },
      remove: async () => {
        await api.optOut(person.id);
        people = people.filter((other) => other.id !== person.id);
        drawPeople();
        findButton();
        news.replaceChildren(h("p", { class: "notice" }, "Removed."));
        find.focus();
        await openEditor(people[0]?.id ?? null);
      },
      write: async () => {
        await openEditor(person.id);
        drafts.scrollIntoView({ block: "start" });
        drafts.focus({ preventScroll: true });
      },
    };
  }

  async function openEditor(personId) {
    await editor?.flush();
    if (!alive || !mountEditor) return;
    editor?.destroy();
    drafts.replaceChildren();
    editor = mountEditor(drafts, { listingId: id, personId, api });
  }

  function searching() {
    findButton({ busy: true });
    news.replaceChildren(
      loading("Looking for a recruiter and two team members. This can take a few minutes."),
    );
  }

  async function show(data) {
    people = data.people;
    news.replaceChildren();
    findButton({ searched: true });
    if (people.length === 0) {
      const text = "Nobody found. This company may not name its people in public.";
      news.replaceChildren(h("p", { class: "notice" }, text));
    }
    drawPeople();
    await openEditor(people[0]?.id ?? null);
  }

  function searchFailed(problem) {
    if (!alive) return;
    findButton();
    news.replaceChildren(h("p", { class: "notice problem", role: "alert" }, problem.message));
  }

  async function research() {
    searching();
    try {
      await editor?.flush();
      const data = await api.research(id);
      if (alive) await show(data);
    } catch (problem) {
      if (problem.code === "already_running") await follow();
      else searchFailed(problem);
    }
  }

  /** Wait for a search that is already running, for example one started before a reload. */
  async function follow() {
    searching();
    try {
      let data = { researching: true };
      while (data.researching) {
        await poll();
        if (!alive) return;
        data = await api.listing(id);
      }
      if (alive) await show(data);
    } catch (problem) {
      searchFailed(problem);
    }
  }

  async function load() {
    element.replaceChildren(back, loading("Loading this role…"));
    let data;
    try {
      data = await api.listing(id);
    } catch (problem) {
      if (alive) element.replaceChildren(back, failed(problem.message, load));
      return;
    }
    mountEditor ??= await loadEditor().catch(() => null);
    if (!alive) return;
    people = data.people;
    listing = data.listing;
    findButton();
    element.replaceChildren(
      back,
      listingHead(data.listing, now(), { marks, onMark }),
      h(
        "div",
        { class: "lanes" },
        h(
          "section",
          { class: "lane", "aria-label": "People to contact" },
          h("div", { class: "section-head" }, h("h2", {}, "People to contact"), find),
          news,
          cards,
          map,
        ),
        h("div", { class: "lane" }, drafts),
      ),
    );
    drawPeople();
    await openEditor(people[0]?.id ?? null);
    if (data.researching) await follow();
  }

  load();
  return {
    unsaved: () => editor?.unsaved?.() ?? false,
    destroy() {
      alive = false;
      editor?.flush();
      editor?.destroy();
    },
  };
}
