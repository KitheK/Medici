// Every live listing, with search, filters and "Refresh now".

import { dayAndTime, daysLeft } from "../app/dates.js";
import { failed, field, h, loading, plural, wait, word } from "../app/dom.js";
import { companyMonogram } from "../app/monogram.js";
import { createMarks, STAGES } from "../app/marks.js";
import { icon } from "../app/icons.js";
import { ring } from "../app/ring.js";
import { overlap } from "../review/review.js";
import {
  activeFilterParts,
  filterListings,
  filtersAreNarrowed,
  isNew,
  ORDERS,
  placesIn,
  preferenceParts,
  SOURCES,
} from "./filter.js";

const STAGE_NAMES = Object.fromEntries(STAGES);
const LIFETIME = 14;
/** How many roles are drawn at first, and how many each "Show more" adds. */
const PAGE = 15;

const FAILED_NAMES = { ...SOURCES, boards: "job boards", refresh: "all sources" };

function iconLabel(row, iconName, text, { check = false } = {}) {
  const label = row.childNodes[check ? 1 : 0];
  if (label?.tagName === "LABEL") label.replaceChildren(icon(iconName), word(text));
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
        h(
          "span",
          { class: left <= 3 ? "days-left urgent" : "days-left" },
          daysLeft(left),
          // The words say it; the ring is only a picture of it.
          h(
            "span",
            { "aria-hidden": "true" },
            ring(left, LIFETIME, { text: "", label: "", tone: left <= 3 ? "warn" : "accent" }),
          ),
        ),
      ),
      h("p", { class: "company" }, company),
      h("h3", {}, title),
      h("p", { class: "muted with-icon" }, icon("place"), listing.locations.join(" \u00b7 ") || "Place not given"),
    ),
    bookmark,
  );
}

const PLACES_SHOWN = 2;

/** The first places, then how many more. The role's own page names them all. */
function placeText(locations) {
  if (locations.length === 0) return "Place not given";
  const more = locations.length - PLACES_SHOWN;
  const named = locations.slice(0, PLACES_SHOWN).join(" \u00b7 ");
  return more > 0 ? `${named} and ${more} more` : named;
}

/**
 * One role in the list. The row is made once and `update` changes it in place, so saving or opening
 * a role never takes away the element that has the focus. `el` is the row, `open` its link.
 */
function listingRow(listing, now, { marks, onMark, onPick, fits = new Map() }) {
  const { id, title, company, locations, days_left: left } = listing;
  const open = onPick
    ? h("button", { type: "button", class: "job-open" }, title)
    : h("a", { href: `#/listing/${id}` }, title);
  if (onPick) open.addEventListener("click", () => onPick(id));
  const save = h("button", { type: "button", class: "bookmark-btn", onclick: () => onMark("saved", id) });
  const newTag = isNew(listing, now) ? h("span", { class: "tag good" }, "New") : null;
  const contactTag = h("span", { class: "tag accent-soft" });
  const stageTag = h("span", { class: "tag stage" });
  const remoteTag = h("span", { class: "tag", hidden: true });
  const overlapSlot = h("span", { class: "job-overlap", "aria-hidden": "true" });
  const el = h(
    "li",
    { class: "job" },
    companyMonogram(company, { id }),
    h(
      "div",
      { class: "job-main" },
      h("h2", {}, open),
      h("p", { class: "company" }, company),
      h(
        "div",
        { class: "job-meta" },
        h("span", { class: "with-icon" }, icon("place"), placeText(locations)),
        remoteTag,
        contactTag,
      ),
      h("div", { class: "job-foot" }, h("p", { class: left <= 3 ? "urgent job-fresh" : "job-fresh" }, daysLeft(left), newTag), save),
    ),
    overlapSlot,
    h("p", { class: "job-tags" }, stageTag),
  );
  let drawn = null;

  function drawOverlap() {
    const match = fits.get(id);
    if (match?.named > 0) {
      const level = overlap(match.have, match.named);
      overlapSlot.replaceChildren(
        ring(match.have, match.named, {
          text: `${match.have}/${match.named}`,
          label: `${match.have} of ${match.named} skills in the posting are in your profile`,
          tone: level?.tone ?? "accent",
        }),
      );
      return;
    }
    overlapSlot.replaceChildren(
      ring(left, LIFETIME, {
        text: String(left),
        label: daysLeft(left),
        tone: left <= 3 ? "warn" : "accent",
      }),
    );
  }

  function update(selected) {
    const saved = marks.has("saved", id);
    const stage = marks.stageOf?.(id) ?? (marks.has("applied", id) ? "applied" : null);
    const contacts = listing.contact_count;
    const fitKey = fits.get(id);
    const state = `${selected} ${saved} ${stage} ${contacts} ${fitKey?.have}-${fitKey?.named}`;
    if (state === drawn) return;
    drawn = state;
    drawOverlap();
    el.classList.toggle("is-selected", selected);
    if (selected) open.setAttribute("aria-current", "page");
    else open.removeAttribute("aria-current");
    save.classList.toggle("is-on", saved);
    save.setAttribute("aria-pressed", saved ? "true" : "false");
    save.setAttribute("aria-label", saved ? `Saved — ${title}` : `Save ${title}`);
    save.replaceChildren(icon("saved", { filled: saved }), word(saved ? "Saved" : "Save"));
    contactTag.hidden = !contacts;
    contactTag.replaceChildren(...(contacts ? [plural(contacts, "contact")] : []));
    stageTag.hidden = !stage;
    stageTag.replaceChildren(...(stage ? [STAGE_NAMES[stage]] : []));
    // Once you have applied, "New" says little, and the tags must fit one line.
    if (newTag) newTag.hidden = Boolean(stage);
  }
  return { el, open, save, update };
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
    onMark,
    onForgotten,
    feedOnly = false,
    onPick = null,
    onReady = null,
  },
) {
  let alive = true;
  let listings = [];
  let chosen = selected;
  let limit = PAGE;
  let rows = new Map();
  const fits = new Map();
  let paintToolbar = null;

  const heading = h("h1", { tabindex: "-1" }, "Open roles in Canada");
  const lastRun = h("p", { class: "muted" });
  const since = h("p", { class: "since", hidden: true });
  const news = h("div", { role: "status" });
  const refreshLabel = word("Refresh now");
  const refreshButton = h(
    "button",
    { type: "button", class: "quiet toolbar-button", onclick: refreshNow },
    icon("refresh"),
    refreshLabel,
  );
  const body = h("div", {});
  const count = h("p", { class: "muted count", role: "status" });
  const list = h("ul", { class: "jobs" });
  const moreButton = h("button", { type: "button", class: "quiet show-more", onclick: showMore });
  const pasteLink = () => h("a", { class: "button main", href: "#/add" }, icon("plus"), "Paste a job");
  const headPaste = pasteLink();
  const allButton = h("button", { type: "button", class: "pill with-icon", onclick: () => only(false) });
  const savedButton = h("button", {
    type: "button",
    class: "pill with-icon",
    onclick: () => only(true),
  });
  const matchesButton = h("button", {
    type: "button",
    class: "pill with-icon",
    onclick: () => showMatches(),
  });
  const views = h(
    "div",
    { class: "pills feed-tabs", role: "group", "aria-label": "Show" },
    allButton,
    savedButton,
    matchesButton,
  );
  const mineButton = h(
    "button",
    { type: "button", class: "pill with-icon", "aria-pressed": "false", onclick: useMine },
    icon("filters"),
    "My fit",
  );
  const mineNews = h("div", { class: "preferences-news", role: "status" });

  /** The saved places, remote choice and words, read again each time so they are never old. */
  async function useMine() {
    mineNews.replaceChildren();
    if (filters.preferences) {
      filters.preferences = null;
      drawFromTop();
      return;
    }
    try {
      const { preferences } = await api.profile();
      if (alive) apply(preferences);
    } catch (error) {
      if (alive) mineNews.replaceChildren(notice(error.message, "notice problem"));
    }
  }

  function apply(preferences) {
    const useful = preferenceParts(preferences).length > 0;
    filters.preferences = useful ? preferences : null;
    mineNews.replaceChildren(
      ...(useful
        ? []
        : [
            h(
              "p",
              { class: "notice" },
              "Your preferences show every role. ",
              h("a", { href: "#/profile/preferences" }, "Say what you look for"),
              ".",
            ),
          ]),
    );
    drawFromTop();
  }
  const activeFilters = h("div", { class: "actions filter-active", hidden: true, role: "status" });
  let clearAllFilters = () => {};

  function only(saved) {
    filters.saved = saved;
    filters.matches = false;
    if (saved || feedOnly) filters.preferences = null;
    drawFromTop();
  }

  async function showMatches() {
    filters.saved = false;
    filters.matches = true;
    mineNews.replaceChildren();
    try {
      const { preferences } = await api.profile();
      if (!alive) return;
      const useful = preferenceParts(preferences).length > 0;
      filters.preferences = useful ? preferences : null;
      if (!useful) {
        mineNews.replaceChildren(
          h(
            "p",
            { class: "notice" },
            "Add preferences to see matches. ",
            h("a", { href: "#/profile/preferences" }, "Set your preferences"),
            ".",
          ),
        );
      }
      drawFromTop();
    } catch (error) {
      if (alive) mineNews.replaceChildren(notice(error.message, "notice problem"));
    }
  }

  function mark(kind, id) {
    const index = matching().findIndex((listing) => listing.id === id);
    marks.toggle(kind, id);
    onMark?.(kind, id);
    draw();
    const left = matching();
    if (index < 0 || left.some((listing) => listing.id === id)) return;
    // The role has left the saved list, and the focused button with it: go on from the same place.
    const next = left[Math.min(index, limit - 1, left.length - 1)];
    if (next) rows.get(next.id).save.focus();
    else nothing.childNodes[1].focus();
  }
  const nothing = h("div", { class: "empty", hidden: true });

  if (feedOnly) {
    element.replaceChildren(news, body);
  } else {
    element.replaceChildren(
      h(
        "div",
        { class: "page-head" },
        h("div", {}, h("p", { class: "eyebrow" }, "Open roles"), heading, lastRun, since),
        h("div", { class: "actions" }, refreshButton, headPaste),
      ),
      news,
      body,
    );
  }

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
    const mine = filters.preferences;
    activeFilters.hidden = parts.length === 0 && !mine;
    if (activeFilters.hidden) {
      activeFilters.replaceChildren();
      return;
    }
    if (mine) {
      const left = listings.length - filterListings(listings, { preferences: mine }, now()).length;
      activeFilters.replaceChildren(
        h(
          "p",
          { class: "muted" },
          `Your preferences leave out ${left} of ${plural(listings.length, "role")}: ${preferenceParts(mine).join(", ")}.`,
          parts.length ? ` Other filters: ${parts.join(", ")}.` : null,
        ),
        h(
          "button",
          { type: "button", class: "quiet", onclick: clearFilters },
          icon("roles"),
          "Show all roles",
        ),
      );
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

  /** Every role the search, filters and order leave, whether or not it is drawn yet. */
  function matching() {
    const found = filterListings(listings, filters, now());
    return filters.saved ? found.filter((listing) => marks.has("saved", listing.id)) : found;
  }

  function countText(drawn, found) {
    const order = (ORDERS[filters.order] ?? ORDERS.newest).toLowerCase();
    if (found === 0) return "No roles to show";
    const narrowed = found < listings.length;
    const of = filters.saved
      ? plural(found, "saved role")
      : narrowed
        ? plural(found, "matching role")
        : String(found);
    return `Showing ${drawn} of ${of}, ${order}`;
  }

  /**
   * Put these rows in the list. Rows already in place are left alone: moving one would drop the
   * focus and could move the list under the reader.
   */
  function placeRows(wanted) {
    const keep = new Set(wanted);
    for (const child of [...list.childNodes]) if (!keep.has(child)) child.remove();
    const there = [...list.childNodes];
    if (there.every((child, index) => child === wanted[index])) list.append(...wanted.slice(there.length));
    else list.replaceChildren(...wanted);
  }

  function draw() {
    const found = matching();
    const drawn = found.slice(0, limit);
    const matchingCount = filterListings(listings, { preferences: filters.preferences }, now()).length;
    const tab = (button, shape, name, number) =>
      button.replaceChildren(shape, word(number === null ? name : `${name} (${number})`));
    tab(allButton, icon("roles"), "All jobs", listings.length);
    tab(savedButton, icon("saved", { filled: filters.saved }), "Saved", marks.count("saved"));
    // Until it is pressed the preferences are not read, so there is nothing to count.
    tab(matchesButton, icon("match"), "Matches", filters.matches ? matchingCount : null);
    allButton.setAttribute("aria-pressed", !filters.saved && !filters.matches ? "true" : "false");
    savedButton.setAttribute("aria-pressed", filters.saved ? "true" : "false");
    matchesButton.setAttribute("aria-pressed", filters.matches ? "true" : "false");
    mineButton.setAttribute("aria-pressed", filters.preferences ? "true" : "false");
    placeRows(
      drawn.map((listing) => {
        if (!rows.has(listing.id))
          rows.set(
            listing.id,
            listingRow(listing, now(), { marks, onMark: mark, onPick, fits: fits ?? new Map() }),
          );
        const row = rows.get(listing.id);
        row.update(listing.id === chosen);
        return row.el;
      }),
    );
    // Set only when it changes, so a screen reader is not told the same count again.
    const said = countText(drawn.length, found.length);
    if (count.textContent !== said) count.textContent = said;
    const rest = found.length - drawn.length;
    moreButton.hidden = rest === 0;
    moreButton.replaceChildren(icon("chevronDown"), `Show ${Math.min(PAGE, rest)} more`);
    nothing.hidden = found.length > 0;
    drawActiveSummary(clearAllFilters);
    if (!nothing.hidden) drawEmptyState();
  }

  /** After a new search, filter or order: the first roles of the new list. */
  function drawFromTop() {
    limit = PAGE;
    draw();
  }

  function showMore() {
    const first = matching()[limit];
    limit += PAGE;
    draw();
    // The first new role is where the button was, so the list need not move.
    if (first) rows.get(first.id).open.focus({ preventScroll: true });
  }

  /** Show the list at least as far as the open role, if the filters leave it in. */
  function reach() {
    limit = Math.max(limit, matching().findIndex((listing) => listing.id === chosen) + 1);
  }

  function controls() {
    const places = placesIn(listings);
    if (!places.includes(filters.place)) filters.place = "";
    const set = (key, value) => {
      filters[key] = value;
      drawFromTop();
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
        preferences: null,
        matches: false,
      });
      for (const { input } of [search, place, source]) input.value = "";
      within.input.value = "0";
      order.input.value = "newest";
      found.input.checked = false;
      drawFromTop();
      search.input.focus();
    }
    clearAllFilters = clear;
    const narrowed = filtersAreNarrowed(filters);
    const filterPills = h("div", { class: "filter-pills" }, place.row, order.row);
    if (feedOnly) {
      const more = h("div", { class: "board-more", id: "board-more" }, source.row, within.row, found.row);
      const filtersButton = h(
        "button",
        { type: "button", class: "quiet toolbar-button filters-button", "aria-controls": "board-more" },
        icon("filters"),
        word("Filters"),
      );
      const open = (on) => {
        more.hidden = !on;
        filtersButton.setAttribute("aria-expanded", on ? "true" : "false");
        filtersButton.parentNode?.classList.toggle("filters-open", on);
      };
      filtersButton.addEventListener("click", () => open(more.hidden));
      return { searchRow: search.row, filterPills, filtersButton, more, open: () => open(narrowed) };
    }
    const panel = h(
      "div",
      { class: "filters", role: "search" },
      search.row,
      filterPills,
      h(
        "details",
        { class: "more", open: narrowed || null },
        h("summary", { class: "filters-summary" }, icon("chevronDown"), icon("filters"), "More filters"),
        h("div", { class: "more-body" }, source.row, within.row, found.row, mineButton),
      ),
    );
    return { panel };
  }

  function drawEmptyState() {
    const narrowed = filtersAreNarrowed(filters) || Boolean(filters.preferences);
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
      h("p", { class: "muted" }, "Found a role somewhere else?"),
      pasteLink(),
    );
  }

  function show(data) {
    listings = data.listings;
    rows = new Map();
    headPaste.hidden = listings.length === 0;
    marks.keepOnly(listings.map((listing) => listing.id));
    onForgotten?.();
    showRefresh(data.refresh);
    if (listings.length === 0) {
      heading.textContent = "No roles yet";
      const hint = "Refresh to fill the list, or paste in a job you have found.";
      body.replaceChildren(h("div", { class: "empty" }, h("p", {}, hint), pasteLink()));
      return;
    }
    heading.textContent = `${plural(listings.length, "open role")} in Canada`;
    const before = marks.lastVisit?.();
    const fresh = before
      ? listings.filter((listing) => Date.parse(listing.added_at) > Date.parse(before)).length
      : 0;
    since.hidden = fresh === 0;
    since.textContent = `${plural(fresh, "role")} added since your last visit`;
    const { panel, open: openFilters, ...toolbar } = controls();
    if (feedOnly) {
      body.replaceChildren(mineNews, count, list, moreButton, nothing);
      paintToolbar?.({ ...toolbar, views, activeFilters, refreshButton });
      openFilters();
    } else {
      body.replaceChildren(
        h("div", { class: "views" }, views, mineButton),
        mineNews,
        panel,
        activeFilters,
        count,
        list,
        moreButton,
        nothing,
      );
    }
    reach();
    draw();
    onReady?.(listings);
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
      preferences: null,
      matches: false,
    });
    limit = PAGE;
    if (listings.length) draw();
  }

  return {
    attachToolbar(callback) {
      paintToolbar = callback;
    },
    setFit(id, match) {
      fits.set(id, match);
      const row = rows.get(id);
      if (row) row.update(chosen === id);
    },
    /** Highlight the listing that is open beside the list. */
    select(id) {
      chosen = id;
      if (listings.length === 0) return;
      reach();
      draw();
    },
    /** A search on the listing's own page found this many people, or one was removed there. */
    setContacts(id, contacts) {
      const listing = listings.find((one) => one.id === id);
      if (!listing) return;
      listing.contact_count = contacts;
      draw();
    },
    /** Redraw after a mark changed elsewhere, for example on the listing itself. */
    redraw: () => listings.length && draw(),
    /** Put the focus on a role's link, if it is in the list as drawn. The list does not move. */
    focusRole(id) {
      const row = rows.get(id);
      if (!row?.el.isConnected) return false;
      row.open.focus({ preventScroll: true });
      return true;
    },
    /** The preferences changed in the profile: a list that uses them follows. */
    preferencesSaved(preferences) {
      if (filters.preferences) apply(preferences);
    },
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
      drawFromTop();
      savedButton.focus();
    },
    showPostedWithin(days) {
      resetFilters();
      filters.within = days;
      filters.order = "newest";
      drawFromTop();
      heading.focus();
    },
    focusList() {
      (list.querySelector(".job-open, .job h2 a") ?? heading).focus({ preventScroll: true });
    },
    destroy() {
      alive = false;
    },
  };
}
