// Your applications, by stage: saved, applied, interviewing, offer, closed. Built from the marks
// in this browser and the live listings, so a role leaves the board when it leaves Medici.

import { daysLeft } from "../app/dates.js";
import { failed, h, loading, plural } from "../app/dom.js";
import { createMarks, STAGES } from "../app/marks.js";
import { icon } from "../app/icons.js";
import { companyMonogram } from "../app/monogram.js";

const COLUMNS = [["saved", "Saved"], ...STAGES];
const MARKS = { saved: "star", applied: "applied", interviewing: "interviewing", offer: "offer", closed: "closed" };

function card(listing, marks, redraw) {
  const select = h(
    "select",
    { "aria-label": `Stage for ${listing.title}` },
    h("option", { value: "" }, "Not applied yet"),
    ...STAGES.map(([key, name]) => h("option", { value: key }, name)),
  );
  select.value = marks.stageOf(listing.id) ?? "";
  select.addEventListener("change", () => {
    marks.setStage(listing.id, select.value || null);
    redraw();
  });
  return h(
    "li",
    { class: "app-card" },
    h(
      "div",
      { class: "job-top" },
      companyMonogram(listing.company),
      h("p", { class: "company" }, listing.company),
    ),
    h("h3", {}, h("a", { href: `#/listing/${listing.id}` }, listing.title)),
    h(
      "p",
      { class: listing.days_left <= 3 ? "urgent with-icon" : "muted with-icon" },
      icon("time"),
      daysLeft(listing.days_left),
    ),
    select,
  );
}

export function mountApplications(element, { api, marks = createMarks(), onChange }) {
  let alive = true;
  let listings = [];
  const board = h("div", { class: "board" });
  const summary = h("p", { class: "lead" });

  function draw() {
    const live = new Map(listings.map((listing) => [listing.id, listing]));
    const stages = marks.byStage();
    const saved = listings
      .filter((listing) => marks.has("saved", listing.id) && !marks.stageOf(listing.id))
      .map((listing) => listing.id);
    const groups = { saved, ...stages };
    const applied = STAGES.reduce((total, [key]) => total + stages[key].length, 0);
    summary.textContent = applied
      ? `${plural(applied, "application")} on the go, ${plural(saved.length, "saved role")} to look at.`
      : "Nothing applied to yet. Save roles from the list, then set a stage on each role's page.";
    board.replaceChildren(
      ...COLUMNS.map(([key, name]) => {
        const ids = groups[key].filter((id) => live.has(id));
        return h(
          "section",
          { class: "column", "aria-label": name },
          h(
            "h2",
            { class: `stage-${key}` },
            h("span", { class: "with-icon" }, icon(MARKS[key]), name),
            h("span", { class: "tag" }, String(ids.length)),
          ),
          ids.length
            ? h("ul", { class: "app-cards" }, ...ids.map((id) => card(live.get(id), marks, redraw)))
            : h("p", { class: "muted" }, "None"),
        );
      }),
    );
  }

  function redraw() {
    draw();
    onChange?.();
  }

  async function load() {
    element.replaceChildren(loading("Loading your applications…"));
    try {
      const data = await api.listings();
      if (!alive) return;
      listings = data.listings;
      marks.keepOnly(listings.map((listing) => listing.id));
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
          h("p", { class: "eyebrow" }, "Tracker"),
          h("h1", { tabindex: "-1" }, "Your applications"),
          summary,
        ),
      ),
      board,
      h(
        "p",
        { class: "hint" },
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
