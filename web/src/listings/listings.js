// Every live listing, with search, filters and "Refresh now".

import { dayAndTime, daysLeft, postedOrAdded } from "../app/dates.js";
import { failed, field, h, link, loading, plural, wait } from "../app/dom.js";
import { companyMonogram } from "../app/monogram.js";
import { createMarks } from "../app/marks.js";
import { filterListings, placesIn, SOURCES } from "./filter.js";

const FAILED_NAMES = { ...SOURCES, boards: "job boards", refresh: "all sources" };

function listingRow(listing, now, { selected, marks, onMark }) {
  const { id, title, company, locations, source, contact_count: contacts } = listing;
  const saved = marks.has("saved", id);
  const star = h(
    "button",
    {
      type: "button",
      class: saved ? "star is-on" : "star",
      "aria-pressed": saved ? "true" : "false",
      "aria-label": `Save ${title}`,
      title: saved ? "Saved" : "Save",
      onclick: () => onMark("saved", id),
    },
    saved ? "\u2605" : "\u2606",
  );
  return h(
    "li",
    { class: selected ? "job is-selected" : "job" },
    h(
      "div",
      { class: "job-top" },
      companyMonogram(company),
      h("p", { class: "company" }, company),
      star,
    ),
    h(
      "h2",
      {},
      h("a", { href: `#/listing/${id}`, "aria-current": selected ? "page" : null }, title),
    ),
    h("p", { class: "muted" }, locations.join(" \u00b7 ") || "Place not given"),
    h(
      "p",
      { class: "job-meta" },
      contacts ? h("span", { class: "tag good" }, plural(contacts, "contact")) : null,
      marks.has("applied", id) ? h("span", { class: "tag accent" }, "Applied") : null,
      h("span", {}, postedOrAdded(listing, now)),
      h("span", { class: listing.days_left <= 2 ? "urgent" : "" }, daysLeft(listing.days_left)),
      h("span", {}, SOURCES[source] ?? source),
    ),
    link(listing.url, "Original posting", { "aria-label": `Original posting for ${title}` }),
  );
}

/** `filters` belongs to the caller, so a search is still there when the user comes back. */
export function mountListings(
  element,
  {
    api,
    filters,
    now = () => new Date(),
    poll = () => wait(2000),
    marks = createMarks(),
    selected = null,
  },
) {
  let alive = true;
  let listings = [];
  let chosen = selected;

  const heading = h("h1", { tabindex: "-1" }, "Open roles in Canada");
  const lastRun = h("p", { class: "muted" });
  const news = h("div", { role: "status" });
  const refreshButton = h(
    "button",
    { type: "button", class: "quiet", onclick: refreshNow },
    "Refresh now",
  );
  const body = h("div", {});
  const count = h("p", { class: "muted count", role: "status" });
  const list = h("ul", { class: "jobs" });
  const allButton = h("button", { type: "button", class: "pill", onclick: () => only(false) });
  const savedButton = h("button", { type: "button", class: "pill", onclick: () => only(true) });
  const views = h("div", { class: "pills", role: "group", "aria-label": "Show" }, allButton, savedButton);

  function only(saved) {
    filters.saved = saved;
    draw();
  }

  function mark(kind, id) {
    marks.toggle(kind, id);
    draw();
  }
  const nothing = h("div", { class: "empty", hidden: true });

  element.replaceChildren(
    h(
      "div",
      { class: "page-head" },
      h("div", {}, heading, lastRun),
      h(
        "div",
        { class: "actions" },
        refreshButton,
        h("a", { class: "button main", href: "#/add" }, "Paste a job"),
      ),
    ),
    news,
    body,
  );

  const notice = (text, style = "notice") => h("p", { class: style }, text);

  function refreshing(running) {
    refreshButton.disabled = running;
    refreshButton.textContent = running ? "Refreshing…" : "Refresh now";
  }

  function showRefresh(state) {
    refreshing(state.running);
    lastRun.textContent = state.last_run_at
      ? `Refreshed ${dayAndTime(state.last_run_at, now())}`
      : "Never refreshed";
    const parts = state.failed.map((name) => FAILED_NAMES[name] ?? name).join(", ");
    news.replaceChildren();
    if (parts && !state.running) news.append(notice(`Could not read: ${parts}.`, "notice problem"));
  }

  function draw() {
    const matching = filterListings(listings, filters);
    const shown = filters.saved
      ? matching.filter((listing) => marks.has("saved", listing.id))
      : matching;
    allButton.textContent = `All (${listings.length})`;
    savedButton.textContent = `Saved (${marks.count("saved")})`;
    allButton.setAttribute("aria-pressed", filters.saved ? "false" : "true");
    savedButton.setAttribute("aria-pressed", filters.saved ? "true" : "false");
    const options = { marks, onMark: mark };
    list.replaceChildren(
      ...shown.map((listing) =>
        listingRow(listing, now(), { ...options, selected: listing.id === chosen }),
      ),
    );
    count.textContent =
      shown.length === listings.length
        ? "Newest first"
        : `Showing ${shown.length} of ${listings.length}, newest first`;
    nothing.hidden = shown.length > 0;
  }

  function controls() {
    const places = placesIn(listings);
    if (!places.includes(filters.place)) filters.place = "";
    const set = (key, value) => {
      filters[key] = value;
      draw();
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
      Object.assign(filters, { query: "", place: "", source: "", found: false, saved: false });
      for (const { input } of [search, place, source]) input.value = "";
      found.input.checked = false;
      draw();
      search.input.focus();
    }
    nothing.replaceChildren(
      h("p", {}, filters.saved ? "No saved roles match." : "No roles match."),
      h("button", { type: "button", class: "quiet", onclick: clear }, "Clear search and filters"),
    );
    const narrowed = Boolean(filters.place || filters.source || filters.found);
    return h(
      "div",
      { class: "filters", role: "search" },
      search.row,
      h(
        "details",
        { class: "more", open: narrowed || null },
        h("summary", {}, "Filters"),
        h("div", { class: "more-body" }, place.row, source.row, found.row),
      ),
    );
  }

  function show(data) {
    listings = data.listings;
    marks.keepOnly(listings.map((listing) => listing.id));
    showRefresh(data.refresh);
    if (listings.length === 0) {
      heading.textContent = "No roles yet";
      const hint = "Refresh to fill the list, or paste in a job you have found.";
      body.replaceChildren(h("p", { class: "empty" }, hint));
      return;
    }
    heading.textContent = `${plural(listings.length, "open role")} in Canada`;
    body.replaceChildren(controls(), views, count, list, nothing);
    draw();
  }

  async function follow() {
    const before = new Set(listings.map((listing) => listing.id));
    let running = true;
    while (running) {
      await poll();
      if (!alive) return;
      const { refresh } = await api.refreshState();
      if (!alive) return;
      showRefresh(refresh);
      running = refresh.running;
    }
    const data = await api.listings();
    if (!alive) return;
    show(data);
    const added = listings.filter((listing) => !before.has(listing.id)).length;
    news.append(notice(added ? `${plural(added, "new role")}.` : "No new roles."));
  }

  function problem(error) {
    if (!alive) return;
    refreshing(false);
    news.replaceChildren(notice(error.message, "notice problem"));
  }

  async function refreshNow() {
    refreshing(true);
    news.replaceChildren();
    try {
      await api.refresh();
      await follow();
    } catch (error) {
      problem(error);
    }
  }

  async function load() {
    body.replaceChildren(loading("Loading roles…"));
    try {
      const data = await api.listings();
      if (!alive) return;
      show(data);
      if (data.refresh.running) follow().catch(problem);
    } catch (error) {
      if (alive) body.replaceChildren(failed(error.message, load));
    }
  }

  load();
  return {
    /** Highlight the listing that is open beside the list. */
    select(id) {
      chosen = id;
      if (listings.length) draw();
    },
    /** Redraw after a mark changed elsewhere, for example on the listing itself. */
    redraw: () => listings.length && draw(),
    destroy() {
      alive = false;
    },
  };
}
