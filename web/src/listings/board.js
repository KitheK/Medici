// Job board: search bar, feed in #rail, and sticky detail pane (Jobright / Simplify Jobs layout).

import { mountListing } from "../review/review.js";
import { countSkills, nothingToCompare } from "../review/fit.js";
import { h, loading } from "../app/dom.js";
import { icon } from "../app/icons.js";
import { mountListings } from "./listings.js";

const LISTING = /^#\/listing\/(\d+)$/;
const onPhone = () => globalThis.matchMedia?.("(max-width: 56rem)") ?? { matches: false, addEventListener() {} };

export function mountJobBoard(
  element,
  { api, filters, marks, onMark, profileApi, now = () => new Date(), go = (hash) => (location.hash = hash) },
) {
  let alive = true;
  let listingScreen = null;
  let chosen = null;
  let listings = [];
  let feedScroll = 0;
  let pageScroll = 0;
  const phone = onPhone();
  const detail = h("section", { class: "job-detail", "aria-label": "Role details" });
  const feedMount = h("div", { class: "feed-inner" });
  const feed = h("aside", { class: "job-feed rail", id: "rail", "aria-label": "Open roles" }, feedMount);
  const toolbarSlot = h("div", { class: "board-toolbar-inner" });
  const toolbar = h("header", { class: "board-toolbar", "aria-label": "Search and filters" }, toolbarSlot);
  const split = h("div", { class: "board-split" }, feed, detail);
  const shell = h("div", { class: "job-board screen" }, toolbar, split);

  element.replaceChildren(shell);

  function showDetailEmpty(message) {
    listingScreen?.destroy();
    listingScreen = null;
    detail.replaceChildren(
      h("div", { class: "detail-empty empty-card" }, h("p", { class: "lead with-icon" }, icon("roles"), message)),
    );
  }

  function openDetail(id) {
    if (!id) {
      showDetailEmpty("Pick a role from the list to see fit, people, and drafts.");
      return;
    }
    listingScreen?.destroy();
    detail.replaceChildren(loading("Loading this role…"));
    listingScreen = mountListing(detail, {
      api,
      id,
      marks,
      onMark,
      onPeople: (listingId, count) => rail.setContacts(listingId, count),
      loadProfile: () => api.profile(),
      layout: "board",
    });
  }

  function pick(id, { updateHash = true, replaceHash = false } = {}) {
    chosen = id;
    rail.select(id);
    if (phone.matches) {
      if (id) {
        feedScroll = feed.scrollTop;
        pageScroll = window.scrollY;
      }
      split.classList.toggle("shows-detail", Boolean(id));
      if (!id) {
        listingScreen?.destroy();
        listingScreen = null;
        detail.replaceChildren();
        window.scrollTo(0, pageScroll);
        feed.scrollTop = feedScroll;
        return;
      }
    }
    openDetail(id);
    if (updateHash) {
      const want = id ? `#/listing/${id}` : "#/";
      if (location.hash !== want) {
        if (replaceHash) history.replaceState(null, "", want);
        else location.hash = want;
      }
    }
  }

  function backToFeed() {
    split.classList.remove("shows-detail");
    pick(null, { updateHash: true });
    rail.focusList();
  }

  const rail = mountListings(feedMount, {
    api,
    filters,
    marks,
    onMark,
    onForgotten: onMark,
    feedOnly: true,
    onReady(list) {
      listings = list;
      warmFit(list);
      if (chosen === null && !phone.matches && list.length > 0) {
        const fromHash = LISTING.exec(location.hash)?.[1];
        pick(fromHash ? Number(fromHash) : list[0].id, {
          updateHash: !fromHash,
          replaceHash: true,
        });
      }
    },
    onPick(id) {
      pick(id, { updateHash: true });
    },
  });

  async function warmFit(list) {
    const profile = await api.profile().catch(() => null);
    if (!alive || !profile || nothingToCompare(profile)) return;
    for (const item of list.slice(0, 20)) {
      if (!alive) return;
      const fit = await api.fit(item.id).catch(() => null);
      if (fit?.asked) rail.setFit(item.id, countSkills(fit));
    }
  }

  function mountToolbar(parts) {
    toolbarSlot.replaceChildren(
      h(
        "div",
        { class: "board-toolbar-row" },
        parts.searchRow,
        h(
          "div",
          { class: "board-toolbar-actions" },
          parts.refreshButton,
          h("a", { class: "button main board-paste", href: "#/add" }, icon("plus"), "Paste a job"),
        ),
      ),
      parts.feedTabs,
      parts.filtersRow,
      parts.activeFilters,
    );
  }

  rail.attachToolbar(mountToolbar);

  if (!phone.matches) showDetailEmpty("Pick a role from the list to see fit, people, and drafts.");

  phone.addEventListener("change", () => {
    if (!alive) return;
    if (phone.matches && chosen) split.classList.add("shows-detail");
    else split.classList.remove("shows-detail");
  });

  return {
    redraw: () => rail.redraw(),
    preferencesSaved: (preferences) => rail.preferencesSaved(preferences),
    show(id) {
      if (id === chosen && id !== null) return;
      if (id) pick(id, { updateHash: false });
      else if (!phone.matches && listings[0]) pick(listings[0].id, { updateHash: false });
      else pick(null, { updateHash: false });
    },
    backToFeed,
    destroy() {
      alive = false;
      listingScreen?.destroy();
      rail.destroy();
    },
    unsaved: () => listingScreen?.unsaved?.() ?? false,
  };
}