// Listings screen with search filters (tests); workspace uses `mountFeed` in the shell.

import { dayAndTime } from "../app/dates.js";
import { field, h, plural } from "../app/dom.js";
import { mountFeed } from "./feed.js";
import { filterListings, placesIn, SOURCES } from "./filter.js";

export { mountFeed } from "./feed.js";
export { mountPaste } from "./paste.js";

const FAILED_NAMES = { ...SOURCES, boards: "job boards", refresh: "all sources" };

export function mountListings(
  element,
  {
    api,
    filters,
    now = () => new Date(),
    poll,
    go = (hash) => {
      globalThis.location.hash = hash;
    },
  },
) {
  let alive = true;
  const heading = h("h1", { tabindex: "-1" }, "Open roles in Canada");
  const lastRun = h("p", { class: "muted" });
  const news = h("div", { role: "status" });
  const filterRow = h("div", { class: "filters", role: "search" });
  const feedHost = h("div", {});
  const count = h("p", { class: "muted count", role: "status" });
  const nothing = h("div", { class: "empty", hidden: true });

  element.replaceChildren(
    h("div", { class: "page-head" }, h("div", {}, heading, lastRun), news),
    filterRow,
    count,
    feedHost,
    nothing,
  );

  let feedControls = null;

  function redraw() {
    const listings = feedControls?.getListings() ?? [];
    const shown = filterListings(listings, filters);
    count.textContent =
      shown.length === listings.length
        ? plural(listings.length, "open role")
        : `Showing ${shown.length} of ${listings.length}`;
    nothing.hidden = shown.length > 0 || listings.length === 0;
    feedControls?.redraw();
  }

  function mountControls(listings) {
    const places = placesIn(listings);
    if (!places.includes(filters.place)) filters.place = "";
    const set = (key, value) => {
      filters[key] = value;
      redraw();
    };
    const search = field({
      label: "Search",
      type: "search",
      value: filters.query,
      placeholder: "Title, company or city",
      oninput: () => set("query", search.input.value),
    });
    search.row.setAttribute("class", "field search");
    const place = field({
      label: "Place",
      options: [["", "Anywhere"], ...places.map((name) => [name, name])],
      value: filters.place,
      onchange: () => set("place", place.input.value),
    });
    const source = field({
      label: "Source",
      options: [["", "Any source"], ...Object.entries(SOURCES)],
      value: filters.source,
      onchange: () => set("source", source.input.value),
    });
    const found = field({
      label: "Found contacts",
      type: "checkbox",
      onchange: () => set("found", found.input.checked),
    });
    found.input.checked = Boolean(filters.found);

    function clear() {
      Object.assign(filters, { query: "", place: "", source: "", found: false });
      for (const { input } of [search, place, source]) input.value = "";
      found.input.checked = false;
      redraw();
      search.input.focus();
    }
    nothing.replaceChildren(
      h("p", {}, "No roles match."),
      h("button", { type: "button", class: "quiet", onclick: clear }, "Clear search and filters"),
    );
    filterRow.replaceChildren(search.row, place.row, source.row, found.row);
  }

  function showData(data) {
    const listings = data.listings;
    const state = data.refresh;
    lastRun.textContent = state?.last_run_at
      ? `Refreshed ${dayAndTime(state.last_run_at, now())}`
      : "Never refreshed";
    const parts = [];
    if (state?.added) {
      parts.push(h("p", { class: "notice" }, `${plural(state.added, "new role")}.`));
    }
    if (state?.failed?.length && !state.running) {
      const names = state.failed.map((name) => FAILED_NAMES[name] ?? name).join(", ");
      parts.push(h("p", { class: "notice problem" }, `Could not read: ${names}.`));
    }
    news.replaceChildren(...parts);
    if (listings.length === 0) {
      heading.textContent = "No roles yet";
      filterRow.replaceChildren();
      count.textContent = "";
      return;
    }
    heading.textContent = `${plural(listings.length, "open role")} in Canada`;
    mountControls(listings);
    redraw();
  }

  feedControls = mountFeed(feedHost, {
    api,
    filters,
    selectedId: null,
    onSelect: (id) => go(`#/listing/${id}`),
    go,
    now,
    poll,
    appliedIds: new Set(),
    onData: (data) => {
      if (alive) showData(data);
    },
  });

  return {
    destroy() {
      alive = false;
      feedControls.destroy();
    },
  };
}