// Every live listing, with search, filters and "Refresh now".

import { dayAndTime, daysLeft, postedOrAdded } from "../app/dates.js";
import { failed, field, h, link, loading, plural, wait } from "../app/dom.js";
import { companyMonogram } from "../app/monogram.js";
import { createMarks, STAGES } from "../app/marks.js";
import { icon } from "../app/icons.js";
import { ring } from "../app/ring.js";
import {
  activeFilterParts,
  filterListings,
  filtersAreNarrowed,
  isNew,
  ORDERS,
  placesIn,
  SOURCES,
} from "./filter.js";

const STAGE_NAMES = Object.fromEntries(STAGES);
const LIFETIME = 14;

const FAILED_NAMES = { ...SOURCES, boards: "job boards", refresh: "all sources" };

function iconLabel(row, iconName, text, { check = false } = {}) {
  const label = row.childNodes[check ? 1 : 0];
  if (label?.tagName === "LABEL") label.replaceChildren(icon(iconName), text);
}

const byNewest = (a, b) =>
  Date.parse(b.posted_at ?? b.added_at) - Date.parse(a.posted_at ?? a.added_at) || b.id - a.id;

/** Compact card for the home spotlight grid. */
export function spotlightListingCard(listing, now, { marks, onMark }) {
  const { id, title, company } = listing;
  const saved = marks.has("saved", id);
  const left = listing.days_left;
  const bookmark = h(
    "button",
    {
      type: "button",
      class: saved ? "bookmark-btn is-on" : "bookmark-btn",
      "aria-pressed": saved ? "true" : "false",
      "aria-label": saved ? `Saved — ${title}` : `Save ${title}`,
      onclick: (event) => {
        event.preventDefault();
        event.stopPropagation();
        onMark("saved", id);
      },
    },
    icon("saved", { filled: saved }),
    saved ? "Saved" : "Save",
  );
  return h(
    "article",
    { class: "spotlight-card" },
    h(
      "a",
      { class: "spotlight-open", href: `#/listing/${id}` },
      h(
        "div",
        { class: "spotlight-top" },
        companyMonogram(company, { id }),
        ring(left, LIFETIME, {
        text: String(left),
        label: daysLeft(left),
        tone: left <= 3 ? "warn" : "accent",
        }),
      ),
      h("p", { class: "company" }, company),
      h("h3", {}, title),
      h("p", { class: "muted with-icon" }, icon("place"), listing.locations.join(" \u00b7 ") || "Place not given"),
    ),
    bookmark,
  );
}

function listingRow(listing, now, { selected, marks, onMark }) {
  const { id, title, company, locations, source, contact_count: contacts } = listing;
  const saved = marks.has("saved", id);
  const bookmark = h(
    "button",
    {
      type: "button",
      class: saved ? "bookmark-btn is-on" : "bookmark-btn",
      "aria-pressed": saved ? "true" : "false",
      "aria-label": saved ? `Saved — ${title}` : `Save ${title}`,
      title: saved ? "Saved" : "Save",
      onclick: () => onMark("saved", id),
    },
    icon("saved", { filled: saved }),
    saved ? "Saved" : "Save",
  );
  const stage = marks.stageOf?.(id) ?? (marks.has("applied", id) ? "applied" : null);
  const left = listing.days_left;
  return h(
    "li",
    { class: selected ? "job is-selected" : "job" },
    h(
      "div",
      { class: "job-top" },
      companyMonogram(company, { id }),
      h("p", { class: "company" }, company),
      ring(left, LIFETIME, {
        text: String(left),
        label: daysLeft(left),
        tone: left <= 3 ? "warn" : "accent",
      }),
    ),
    h(
      "h2",
      {},
      h("a", { href: `#/listing/${id}`, "aria-current": selected ? "page" : null }, title),
    ),
    h("p", { class: "muted with-icon" }, icon("place"), locations.join(" \u00b7 ") || "Place not given"),
    h(
      "p",
      { class: "job-tags" },
      isNew(listing, now) ? h("span", { class: "tag accent tag-live" }, icon("new"), "New") : null,
      contacts ? h("span", { class: "tag good" }, icon("people"), plural(contacts, "contact")) : null,
      stage ? h("span", { class: "tag stage" }, icon(stage), STAGE_NAMES[stage]) : null,
    ),
    h(
      "p",
      { class: "job-meta" },
      h("span", {}, icon("posted"), postedOrAdded(listing, now)),
      h(
        "span",
        { class: left <= 3 ? "urgent tag-live-warn" : "" },
        icon(left <= 3 ? "ending" : "time"),
        daysLeft(left),
      ),
      h("span", {}, icon("source"), SOURCES[source] ?? source),
    ),
    h(
      "div",
      { class: "job-foot" },
      link(listing.url, ["Original posting", icon("external")], {
        "aria-label": `Original posting for ${title}`,
      }),
      bookmark,
    ),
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
  const since = h("p", { class: "since", hidden: true });
  const news = h("div", { role: "status" });
  const refreshLabel = h("span", {}, "Refresh now");
  const refreshButton = h(
    "button",
    { type: "button", class: "quiet", onclick: refreshNow },
    icon("refresh"),
    refreshLabel,
  );
  const body = h("div", {});
  const count = h("p", { class: "muted count", role: "status" });
  const list = h("ul", { class: "jobs" });
  const allButton = h("button", { type: "button", class: "pill with-icon", onclick: () => only(false) });
  const savedButton = h("button", {
    type: "button",
    class: "pill with-icon",
    onclick: () => only(true),
  });
  const views = h("div", { class: "pills", role: "group", "aria-label": "Show" }, allButton, savedButton);
  const activeFilters = h("div", { class: "actions filter-active", hidden: true, role: "status" });
  let clearAllFilters = () => {};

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
      h("div", {}, h("p", { class: "eyebrow" }, "Open roles"), heading, lastRun, since),
      h(
        "div",
        { class: "actions" },
        refreshButton,
        h("a", { class: "button main", href: "#/add" }, icon("plus"), "Paste a job"),
      ),
    ),
    news,
    body,
  );

  const notice = (text, style = "notice") => h("p", { class: style }, text);

  function refreshing(running) {
    refreshButton.disabled = running;
    refreshButton.classList.toggle("is-spinning", running);
    refreshLabel.textContent = running ? "Refreshing…" : "Refresh now";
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

  function drawActiveSummary(clearFilters) {
    const parts = activeFilterParts(filters);
    activeFilters.hidden = parts.length === 0;
    if (parts.length === 0) {
      activeFilters.replaceChildren();
      return;
    }
    activeFilters.replaceChildren(
      h(
        "p",
        { class: "muted with-icon" },
        icon("filters"),
        `Active filters: ${parts.join(", ")}`,
      ),
      h(
        "button",
        { type: "button", class: "quiet", onclick: clearFilters },
        icon("no"),
        "Clear filters",
      ),
    );
  }

  function draw() {
    const matching = filterListings(listings, filters, now());
    const shown = filters.saved
      ? matching.filter((listing) => marks.has("saved", listing.id))
      : matching;
    allButton.replaceChildren(icon("roles"), `All (${listings.length})`);
    savedButton.replaceChildren(icon("saved", { filled: filters.saved }), `Saved (${marks.count("saved")})`);
    allButton.setAttribute("aria-pressed", filters.saved ? "false" : "true");
    savedButton.setAttribute("aria-pressed", filters.saved ? "true" : "false");
    const options = { marks, onMark: mark };
    list.replaceChildren(
      ...shown.map((listing) =>
        listingRow(listing, now(), { ...options, selected: listing.id === chosen }),
      ),
    );
    const order = (ORDERS[filters.order] ?? ORDERS.newest).toLowerCase();
    count.textContent =
      shown.length === listings.length
        ? ORDERS[filters.order] ?? ORDERS.newest
        : `Showing ${shown.length} of ${listings.length}, ${order}`;
    nothing.hidden = shown.length > 0;
    drawActiveSummary(clearAllFilters);
    if (!nothing.hidden) drawEmptyState();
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
    iconLabel(search.row, "search", "Search");
    const place = field({
      label: "Place",
      options: [["", "Anywhere"], ...places.map((name) => [name, name])],
      value: filters.place,
      onchange: () => set("place", place.input.value),
    });
    iconLabel(place.row, "place", "Place");
    const source = field({
      label: "Source",
      options: [["", "Any source"], ...Object.entries(SOURCES)],
      value: filters.source,
      onchange: () => set("source", source.input.value),
    });
    iconLabel(source.row, "source", "Source");
    const found = field({
      label: "Found contacts",
      type: "checkbox",
      onchange: () => set("found", found.input.checked),
    });
    found.input.checked = Boolean(filters.found);
    iconLabel(found.row, "people", "Found contacts", { check: true });
    const within = field({
      label: "Posted within",
      options: [["0", "Any time"], ["1", "A day"], ["2", "2 days"], ["3", "3 days"], ["7", "A week"]],
      value: String(filters.within ?? 0),
      onchange: () => set("within", Number(within.input.value)),
    });
    iconLabel(within.row, "posted", "Posted within");
    const order = field({
      label: "Order",
      options: Object.entries(ORDERS),
      value: filters.order ?? "newest",
      onchange: () => set("order", order.input.value),
    });
    iconLabel(order.row, "time", "Order");

    function clear() {
      Object.assign(filters, {
        query: "",
        place: "",
        source: "",
        found: false,
        saved: false,
        within: 0,
        order: "newest",
      });
      for (const { input } of [search, place, source]) input.value = "";
      within.input.value = "0";
      order.input.value = "newest";
      found.input.checked = false;
      draw();
      search.input.focus();
    }
    clearAllFilters = clear;
    const narrowed = filtersAreNarrowed(filters);
    return h(
      "div",
      { class: "filters", role: "search" },
      search.row,
      h(
        "details",
        { class: "more", open: narrowed || null },
        h("summary", { class: "filters-summary" }, icon("chevronDown"), icon("filters"), "Filters"),
        h(
          "div",
          { class: "more-body" },
          place.row,
          source.row,
          within.row,
          order.row,
          found.row,
        ),
      ),
    );
  }

  function drawEmptyState() {
    const narrowed = filtersAreNarrowed(filters);
    if (filters.saved) {
      const message =
        narrowed || filters.query
          ? "No saved roles match these filters."
          : "No saved roles yet.";
      nothing.replaceChildren(
        h("p", { class: "with-icon" }, icon("saved"), message),
        narrowed || filters.query
          ? h(
              "button",
              { type: "button", class: "quiet", onclick: () => clearAllFilters() },
              icon("no"),
              "Clear filters",
            )
          : h(
              "button",
              { type: "button", class: "quiet", onclick: () => only(false) },
              icon("roles"),
              "Browse all roles",
            ),
      );
      return;
    }
    nothing.replaceChildren(
      h("p", { class: "with-icon" }, icon("search"), "No roles match these filters."),
      h(
        "button",
        { type: "button", class: "quiet", onclick: () => clearAllFilters() },
        icon("no"),
        "Clear search and filters",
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
    const before = marks.lastVisit?.();
    const fresh = before
      ? listings.filter((listing) => Date.parse(listing.added_at) > Date.parse(before)).length
      : 0;
    since.hidden = fresh === 0;
    since.textContent = `${plural(fresh, "role")} added since your last visit`;
    body.replaceChildren(views, controls(), activeFilters, count, list, nothing);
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
  marks.visited?.(now());
  function resetFilters() {
    Object.assign(filters, {
      query: "",
      place: "",
      source: "",
      found: false,
      saved: false,
      within: 0,
      order: "newest",
    });
    if (listings.length) draw();
  }

  return {
    /** Highlight the listing that is open beside the list. */
    select(id) {
      chosen = id;
      if (listings.length) draw();
    },
    /** Redraw after a mark changed elsewhere, for example on the listing itself. */
    redraw: () => listings.length && draw(),
    newest(count = 3) {
      return [...listings].sort(byNewest).slice(0, count);
    },
    showAll() {
      resetFilters();
      heading.focus();
    },
    showSavedOnly() {
      resetFilters();
      filters.saved = true;
      draw();
      savedButton.focus();
    },
    showPostedWithin(days) {
      resetFilters();
      filters.within = days;
      filters.order = "newest";
      draw();
      heading.focus();
    },
    focusList() {
      heading.focus();
    },
    destroy() {
      alive = false;
    },
  };
}
