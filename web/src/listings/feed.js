// Open roles rail: listings from the API, saved filter, add-role entry.

import { daysLeft, postedOrAdded } from "../app/dates.js";
import { fitGauge } from "../app/fit-gauge.js";
import { matchScore } from "../app/fit.js";
import { companyMonogram } from "../app/monogram.js";
import { loadSavedIds, toggleSaved } from "../app/storage.js";
import { failed, field, h, link, loading, plural, wait } from "../app/dom.js";
import { filterListings, placesIn, SOURCES } from "./filter.js";

const FAILED_NAMES = { ...SOURCES, boards: "job boards", refresh: "all sources" };

function saveButton(listingId, saved, onChange) {
  const btn = h("button", {
    type: "button",
    class: saved ? "save-role is-saved" : "save-role",
    "aria-label": saved ? "Remove bookmark" : "Save role",
    "aria-pressed": saved ? "true" : "false",
    onclick: (event) => {
      event.stopPropagation();
      onChange(toggleSaved(listingId));
    },
  });
  btn.textContent = saved ? "★" : "☆";
  return btn;
}

function jobCard(listing, { selected, saved, applied, now, onSelect, onSaved }) {
  const score = matchScore(listing);
  const card = h("div", { class: "job-card", "aria-current": selected ? "true" : null });
  const select = h(
    "button",
    {
      type: "button",
      class: "job-card-select",
      "data-testid": `job-${listing.id}`,
      onclick: () => onSelect(listing.id),
    },
    h(
      "div",
      { class: "job-card-top" },
      h(
        "span",
        { class: "job-company" },
        companyMonogram(listing.company),
        listing.company,
      ),
      fitGauge(score, { size: "sm" }),
    ),
    h("span", { class: "job-title" }, listing.title),
    h("span", { class: "job-meta" }, listing.locations.join(" · ") || "Place not given"),
    h(
      "span",
      { class: "job-foot" },
      listing.contact_count
        ? h("span", {}, plural(listing.contact_count, "contact"))
        : null,
      h("span", {}, postedOrAdded(listing, now)),
      h("span", {}, daysLeft(listing.days_left)),
    ),
    link(listing.url, "Original posting", { "aria-label": `Original posting for ${listing.title}` }),
    h("span", { class: "job-chip-meta" }, SOURCES[listing.source] ?? listing.source),
  );
  if (applied) {
    card.append(h("span", { class: "applied-flag tag" }, "Marked as applied"));
  }
  card.append(select, saveButton(listing.id, saved, onSaved));
  card.append(
    h(
      "a",
      {
        class: "visually-hidden",
        href: `#/listing/${listing.id}`,
      },
      listing.title,
    ),
  );
  return card;
}

export function mountFeed(
  element,
  {
    api,
    filters,
    selectedId,
    onSelect,
    go,
    now = () => new Date(),
    poll = () => wait(2000),
    appliedIds = new Set(),
    onData,
  },
) {
  let alive = true;
  let listings = [];
  let feedFilter = "all";
  let savedIds = loadSavedIds();

  const list = h("div", { class: "feed-list" });
  const news = h("div", { role: "status" });
  const refreshBtn = h(
    "button",
    { type: "button", class: "btn btn-quiet", "data-refresh": "true" },
    "Refresh now",
  );

  const allBtn = h("button", {
    type: "button",
    class: "pill",
    "data-testid": "feed-filter-all",
    onclick: () => setFilter("all"),
  });
  const savedBtn = h("button", {
    type: "button",
    class: "pill",
    "data-testid": "feed-filter-saved",
    onclick: () => setFilter("saved"),
  });

  element.replaceChildren(
    h(
      "div",
      { class: "feed-toolbar" },
      h("div", { class: "feed-label" }, "Open roles"),
      h(
        "div",
        { class: "feed-filters", role: "group", "aria-label": "Role filters" },
        allBtn,
        savedBtn,
      ),
      h(
        "div",
        { class: "row" },
        h(
          "button",
          { type: "button", class: "btn btn-quiet", onclick: () => go("#/add") },
          "Paste a job",
        ),
        refreshBtn,
      ),
    ),
    news,
    list,
  );

  function setFilter(mode) {
    feedFilter = mode;
    draw();
  }

  function updateFilterButtons() {
    allBtn.textContent = `All (${listings.length})`;
    savedBtn.textContent = `Saved (${savedIds.length})`;
    allBtn.setAttribute("aria-pressed", feedFilter === "all" ? "true" : "false");
    savedBtn.setAttribute("aria-pressed", feedFilter === "saved" ? "true" : "false");
  }

  function visible() {
    let rows = filterListings(listings, filters);
    if (feedFilter === "saved") {
      const saved = new Set(savedIds);
      rows = rows.filter((row) => saved.has(row.id));
    }
    return rows;
  }

  function draw() {
    updateFilterButtons();
    const shown = visible();
    if (shown.length === 0) {
      list.replaceChildren(
        h(
          "div",
          { class: "feed-empty", "data-testid": "saved-empty" },
          h("p", {}, feedFilter === "saved" ? "No saved roles yet." : "No roles match."),
          feedFilter === "all"
            ? h("button", { type: "button", class: "btn", onclick: () => go("#/add") }, "Paste a job")
            : null,
        ),
      );
      return;
    }
    list.replaceChildren(
      ...shown.map((listing) =>
        jobCard(listing, {
          selected: listing.id === selectedId,
          saved: savedIds.includes(listing.id),
          applied: appliedIds.has(listing.id),
          now: now(),
          onSelect,
          onSaved: (next) => {
            savedIds = next;
            draw();
          },
        }),
      ),
    );
  }

  async function refreshNow() {
    refreshBtn.disabled = true;
    news.replaceChildren(loading("Refreshing sources…"));
    const before = new Set(listings.map((row) => row.id));
    try {
      await api.refresh();
      await followRefresh({ announce: true, before });
    } catch (error) {
      news.replaceChildren(h("p", { class: "notice problem" }, error.message));
    } finally {
      refreshBtn.disabled = false;
    }
  }

  async function followRefresh({ announce = false, before = new Set() } = {}) {
    let running = true;
    while (running) {
      await poll();
      if (!alive) return;
      const { refresh } = await api.refreshState();
      running = refresh.running;
    }
    const data = await api.listings();
    if (!alive) return;
    if (announce) {
      const added = data.listings.filter((row) => !before.has(row.id)).length;
      news.replaceChildren(
        h("p", { class: "notice" }, added ? `${plural(added, "new role")}.` : "No new roles."),
      );
      if (data.refresh?.failed?.length) {
        const parts = data.refresh.failed
          .map((name) => FAILED_NAMES?.[name] ?? name)
          .join(", ");
        news.append(h("p", { class: "notice problem" }, `Could not read: ${parts}.`));
      }
    }
    show(data);
  }

  function show(data) {
    listings = data.listings;
    news.replaceChildren();
    onData?.(data);
    draw();
  }

  async function load() {
    list.replaceChildren(loading("Loading roles…"));
    try {
      const data = await api.listings();
      if (!alive) return;
      show(data);
      if (data.refresh?.running) followRefresh();
    } catch (error) {
      if (alive) list.replaceChildren(failed(error.message, load));
    }
  }

  refreshBtn.addEventListener("click", refreshNow);
  load();

  return {
    destroy() {
      alive = false;
    },
    redraw: draw,
    getListings: () => listings,
    mountSearch(parent) {
      const places = placesIn(listings);
      const search = field({
        label: "Search",
        type: "search",
        value: filters.query ?? "",
        placeholder: "Title, company or city",
        oninput: () => {
          filters.query = search.input.value;
          draw();
        },
      });
      parent.replaceChildren(search.row);
    },
  };
}

/** Standalone listings page (tests and legacy hash `#/` without workspace). */
export function mountListings(element, options) {
  const filters = options.filters ?? {};
  let selected = null;
  return mountFeed(element, {
    ...options,
    filters,
    selectedId: selected,
    onSelect: (id) => {
      options.go?.(`#/listing/${id}`);
    },
    go: options.go ?? ((hash) => {
      globalThis.location.hash = hash;
    }),
  });
}