// Every live listing, with search, filters and "Refresh now".

import { dayAndTime, daysLeft, postedOrAdded } from "../app/dates.js";
import { failed, field, h, link, loading, plural, wait } from "../app/dom.js";
import { filterListings, placesIn, SOURCES } from "./filter.js";

const FAILED_NAMES = { ...SOURCES, boards: "job boards", refresh: "all sources" };

function listingRow(listing, now) {
  const { id, title, company, locations, source, contact_count: contacts } = listing;
  return h(
    "li",
    { class: "row" },
    h(
      "div",
      { class: "row-main" },
      h("h2", {}, h("a", { href: `#/listing/${id}` }, title)),
      h("p", { class: "company" }, company),
      h("p", { class: "muted" }, locations.join(" · ") || "Place not given"),
    ),
    h(
      "div",
      { class: "row-side" },
      contacts ? h("p", { class: "tag good" }, plural(contacts, "contact")) : null,
      h("p", { class: "muted" }, postedOrAdded(listing, now)),
      h("p", { class: listing.days_left <= 2 ? "urgent" : "muted" }, daysLeft(listing.days_left)),
      h("p", { class: "muted" }, SOURCES[source] ?? source),
      link(listing.url, "Original posting", { "aria-label": `Original posting for ${title}` }),
    ),
  );
}

/** `filters` belongs to the caller, so a search is still there when the user comes back. */
export function mountListings(
  element,
  { api, filters, now = () => new Date(), poll = () => wait(2000) },
) {
  let alive = true;
  let listings = [];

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
  const list = h("ul", { class: "rows" });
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
    const shown = filterListings(listings, filters);
    list.replaceChildren(...shown.map((listing) => listingRow(listing, now())));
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
      Object.assign(filters, { query: "", place: "", source: "", found: false });
      for (const { input } of [search, place, source]) input.value = "";
      found.input.checked = false;
      draw();
      search.input.focus();
    }
    nothing.replaceChildren(
      h("p", {}, "No roles match."),
      h("button", { type: "button", class: "quiet", onclick: clear }, "Clear search and filters"),
    );
    return h(
      "div",
      { class: "filters", role: "search" },
      search.row,
      place.row,
      source.row,
      found.row,
    );
  }

  function show(data) {
    listings = data.listings;
    showRefresh(data.refresh);
    if (listings.length === 0) {
      heading.textContent = "No roles yet";
      const hint = "Refresh to fill the list, or paste in a job you have found.";
      body.replaceChildren(h("p", { class: "empty" }, hint));
      return;
    }
    heading.textContent = `${plural(listings.length, "open role")} in Canada`;
    body.replaceChildren(controls(), count, list, nothing);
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
    destroy() {
      alive = false;
    },
  };
}
