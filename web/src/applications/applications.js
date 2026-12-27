// Your applications, by stage: saved, applied, interviewing, offer, closed. Built from the marks
// in this browser and the live listings, so a role leaves the board when it leaves Medici.

import { daysLeft } from "../app/dates.js";
import { failed, h, loading, plural } from "../app/dom.js";
import { createMarks, STAGES } from "../app/marks.js";
import { icon } from "../app/icons.js";
import { companyMonogram } from "../app/monogram.js";

const COLUMNS = [["saved", "Saved"], ...STAGES];
const MARKS = {
  saved: "saved",
  applied: "applied",
  interviewing: "interviewing",
  offer: "offer",
  closed: "closed",
};

const EMPTY = {
  saved: {
    line: "No saved roles in this column yet.",
    hint: "Save a role from Roles, then set its stage when you are ready.",
  },
  applied: {
    line: "Nothing marked Applied yet.",
    hint: "Open a role and pick Applied when you have put in an application.",
  },
  interviewing: {
    line: "Nothing interviewing yet.",
    hint: "Move a role here from its card when conversations start.",
  },
  offer: {
    line: "No offers tracked here.",
    hint: "Set Offer on a role when you have one to compare.",
  },
  closed: {
    line: "No closed roles.",
    hint: "Mark a role Closed when you are done with it.",
  },
};

const OPEN_ROLES = () => h("a", { href: "#/", class: "quiet small with-icon" }, icon("roles"), "Jobs");

function untrack(id, marks) {
  if (marks.has("saved", id)) marks.toggle("saved", id);
  marks.setStage(id, null);
}

const NAMES = { "": "Saved", ...Object.fromEntries(STAGES) };

function card(listing, marks, moved, selects) {
  const urgent = listing.days_left <= 3;
  const select = h(
    "select",
    { "aria-label": `Stage for ${listing.title}` },
    h("option", { value: "" }, "Not applied yet"),
    ...STAGES.map(([key, name]) => h("option", { value: key }, name)),
  );
  select.value = marks.stageOf(listing.id) ?? "";
  select.addEventListener("change", () => {
    const stage = select.value;
    marks.setStage(listing.id, stage || null);
    // With no stage and no Save mark the role is on the board no more.
    const gone = !stage && !marks.has("saved", listing.id);
    moved(listing.id, gone ? `${listing.title} is off the board.` : `${listing.title} is now in ${NAMES[stage]}.`);
  });
  selects.set(listing.id, select);
  const daysRow = h(
    "p",
    {
      class: urgent ? "urgent tone-warn with-icon" : "muted with-icon",
    },
    icon(urgent ? "caution" : "time"),
    urgent ? `Take care — ${daysLeft(listing.days_left)}` : daysLeft(listing.days_left),
  );
  return h(
    "li",
    { class: "app-card" },
    h(
      "div",
      { class: "job-top" },
      companyMonogram(listing.company, { id: listing.id }),
      h("p", { class: "company" }, listing.company),
    ),
    h("h3", {}, h("a", { href: `#/listing/${listing.id}` }, listing.title)),
    daysRow,
    h(
      "div",
      { class: "with-icon" },
      icon("filters"),
      select,
    ),
    h(
      "div",
      { class: "actions" },
      h(
        "a",
        { href: `#/listing/${listing.id}`, class: "quiet small with-icon" },
        icon("arrow"),
        "Open role",
      ),
      h(
        "button",
        {
          type: "button",
          class: "quiet small with-icon",
          onclick: () => {
            untrack(listing.id, marks);
            moved(listing.id, `${listing.title} is off the board.`);
          },
        },
        icon("remove"),
        "Remove from tracker",
      ),
    ),
  );
}

function emptyColumn(key) {
  const copy = EMPTY[key];
  return h(
    "div",
    { class: "empty" },
    h("p", { class: "muted with-icon" }, icon(MARKS[key]), copy.line),
    h("p", { class: "muted" }, copy.hint),
    OPEN_ROLES(),
  );
}

function totalTracked(groups) {
  const staged = STAGES.reduce((total, [key]) => total + groups[key].length, 0);
  return staged + groups.saved.length;
}

export function mountApplications(element, { api, marks = createMarks(), onChange }) {
  let alive = true;
  let listings = [];
  let filter = "all";
  let selects = new Map(); // each role's stage picker, as drawn now
  const board = h("div", { class: "board board-columns" });
  const said = h("p", { class: "status", role: "status" });
  const summary = h("p", { class: "lead" });
  const entries = [["all", "All stages"], ...COLUMNS.map(([key, name]) => [key, name])];
  const filterSelect = h(
    "select",
    { "aria-label": "Show stage" },
    ...entries.map(([key, name]) => h("option", { value: key }, name)),
  );
  filterSelect.value = filter;
  filterSelect.addEventListener("change", () => {
    filter = filterSelect.value;
    draw();
  });

  const filtersEl = h(
    "div",
    { class: "filters" },
    h("p", { class: "eyebrow with-icon" }, icon("filters"), "Show"),
    h("div", { class: "with-icon" }, icon("board"), filterSelect),
  );

  function draw() {
    const live = new Map(listings.map((listing) => [listing.id, listing]));
    const stages = marks.byStage();
    const saved = listings
      .filter((listing) => marks.has("saved", listing.id) && !marks.stageOf(listing.id))
      .map((listing) => listing.id);
    const groups = { saved, ...stages };
    for (const key of Object.keys(groups)) {
      groups[key] = groups[key].filter((id) => live.has(id));
    }
    const applied = STAGES.reduce((total, [key]) => total + groups[key].length, 0);
    const tracked = totalTracked(groups);

    if (!tracked) {
      summary.textContent = "";
    } else if (!applied) {
      summary.textContent = `${plural(groups.saved.length, "saved role")} to look at. Nothing applied yet.`;
    } else {
      summary.textContent = `${plural(applied, "application")} on the go, ${plural(groups.saved.length, "saved role")} to look at.`;
    }

    const visible = filter === "all" ? COLUMNS : COLUMNS.filter(([key]) => key === filter);

    if (!tracked && filter === "all") {
      board.replaceChildren(
        h(
          "div",
          { class: "empty empty-card" },
          h("p", { class: "lead with-icon" }, icon("board"), "Nothing tracked yet."),
          h("p", { class: "muted" }, "Save a role from the list, open it, and pick a stage when you apply."),
          OPEN_ROLES(),
        ),
      );
      return;
    }

    selects = new Map();
    board.replaceChildren(
      ...visible.map(([key, name]) => {
        const ids = groups[key];
        const count = ids.length;
        const tagClass = count && key === "offer" ? "tag good" : count ? "tag strong" : "tag";
        return h(
          "section",
          { class: "column", "aria-label": name },
          h(
            "h2",
            { class: `stage-${key}` },
            h("span", { class: "with-icon" }, icon(MARKS[key]), name),
            h("span", { class: tagClass }, icon("info"), `${count} ${count === 1 ? "role" : "roles"}`),
          ),
          count
            ? h("ul", { class: "app-cards" }, ...ids.map((id) => card(live.get(id), marks, moved, selects)))
            : emptyColumn(key),
        );
      }),
    );
  }

  /** The board is drawn again, so the focus goes to the same role's picker, or to the filter. */
  function moved(id, message) {
    draw();
    said.textContent = message;
    (selects.get(id) ?? filterSelect).focus();
    onChange?.();
  }

  async function load() {
    element.replaceChildren(loading("Loading your applications…"));
    try {
      const data = await api.listings();
      if (!alive) return;
      listings = data.listings;
      marks.keepOnly(listings.map((listing) => listing.id));
      onChange?.();
    } catch (error) {
      if (alive) element.replaceChildren(failed(error.message, load));
      return;
    }
    element.replaceChildren(
      h(
        "div",
        { class: "page-head" },
        h(
          "div",
          {},
          h("p", { class: "eyebrow with-icon" }, icon("board"), "Tracker"),
          h("h1", { tabindex: "-1" }, "Application tracker"),
          summary,
        ),
      ),
      filtersEl,
      said,
      h("div", { class: "board-shell" }, board),
      h(
        "p",
        { class: "hint with-icon" },
        icon("lock"),
        "Kept in this browser only. A role leaves this board when its listing leaves Medici, 14 days after it was added.",
      ),
    );
    draw();
  }

  load();
  return {
    destroy() {
      alive = false;
    },
  };
}