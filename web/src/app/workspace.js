// Option C shell: feed rail, people/resume lanes, drawers, hash routes.

import { mountFeed } from "../listings/feed.js";
import { mountPaste } from "../listings/paste.js";
import { mountFacts } from "./facts.js";
import { mountPeopleLane } from "../review/people-lane.js";
import { mountEditor } from "../editor/index.js";
import { mountMindMap } from "../map/index.js";
import { mountPrivacy } from "../legal/privacy.js";
import { brandLockup, mediciLogo } from "./brand.js";
import { fitGauge } from "./fit-gauge.js";
import { fitBreakdown } from "./fit-breakdown.js";
import { matchScore } from "./fit.js";
import { companyMonogram } from "./monogram.js";
import { h, link, loading } from "./dom.js";
import { applyTheme, loadTheme, saveTheme } from "./theme.js";
import { loadApplied, markApplied } from "./storage.js";

const importEditor = mountEditor;

export function createWorkspace(root, { api }) {
  let theme = loadTheme();
  applyTheme(theme);
  let selectedId = null;
  let listingDetail = null;
  let mobileLane = "resume";
  let applied = loadApplied();
  const filters = {};
  let screen = null;
  let editor = null;
  let peopleLane = null;
  let shownHash = "";

  const mainPane = h("main", { class: "main", id: "main", tabindex: "-1" });
  const feedHost = h("aside", { class: "feed", "aria-label": "Open roles" });
  const overlay = h("div", { class: "screen-overlay", hidden: true });
  const drawerRoot = h("div", { hidden: true });

  const themeBtn = h("button", {
    type: "button",
    class: "btn",
    "data-testid": "theme-toggle",
    onclick: () => {
      theme = theme === "light" ? "dark" : "light";
      applyTheme(theme);
      saveTheme(theme);
      themeBtn.textContent = theme === "light" ? "Dark" : "Light";
      themeBtn.setAttribute("aria-label", theme === "light" ? "Dark mode" : "Light mode");
    },
  });
  themeBtn.textContent = theme === "light" ? "Dark" : "Light";
  themeBtn.setAttribute("aria-label", theme === "light" ? "Dark mode" : "Light mode");

  const appliedBtn = h("button", {
    type: "button",
    class: "btn",
    "data-testid": "open-applied",
    onclick: () => openDrawer("applied"),
  });
  const privacyBtn = h("button", {
    type: "button",
    class: "btn",
    onclick: () => go("#/privacy"),
  }, "Privacy");
  const mapBtn = h("button", {
    type: "button",
    class: "btn",
    onclick: () => openDrawer("map"),
  }, "Network");

  function updateAppliedLabel() {
    appliedBtn.textContent = `Applications (${applied.length})`;
    appliedBtn.setAttribute("aria-label", `Applications (${applied.length})`);
  }
  updateAppliedLabel();

  root.replaceChildren(
    h(
      "header",
      { class: "topbar" },
      brandLockup(),
      h(
        "div",
        { class: "top-actions" },
        h("span", { class: "tag" }, "Saved locally"),
        mapBtn,
        privacyBtn,
        appliedBtn,
        themeBtn,
      ),
    ),
    h("div", { class: "workspace" }, feedHost, mainPane),
    drawerRoot,
    overlay,
  );

  const feed = mountFeed(feedHost, {
    api,
    filters,
    selectedId,
    onSelect: (id) => go(`#/listing/${id}`),
    go,
    appliedIds: new Set(applied.map((row) => row.listing_id)),
  });

  function go(hash) {
    location.hash = hash;
  }

  function closeDrawer() {
    drawerRoot.hidden = true;
    drawerRoot.replaceChildren();
  }

  function openDrawer(kind) {
    drawerRoot.hidden = false;
    const panel = h("div", { class: "drawer-backdrop", onclick: (event) => {
      if (event.target === panel) closeDrawer();
    } });
    const drawer = h("div", { class: "drawer" });
    if (kind === "applied") {
      drawer.append(
        h("h2", {}, mediciLogo({ size: 28 }), " Applications"),
        h("button", { type: "button", class: "btn btn-quiet", onclick: closeDrawer }, "Close"),
        ...applied.map((row) =>
          h(
            "div",
            { class: "applied-item" },
            h("strong", {}, row.title ?? "Role"),
            h("p", { class: "muted" }, row.company ?? ""),
            h("span", { class: "pipeline-pill pipeline-applied" }, "Marked as applied"),
          ),
        ),
        applied.length === 0 ? h("p", { class: "muted" }, "No applications tracked yet.") : null,
      );
    } else if (kind === "map" && listingDetail) {
      drawer.append(
        h("h2", {}, "Outreach map"),
        h("button", { type: "button", class: "btn btn-quiet", onclick: closeDrawer }, "Close"),
        h("div", { "data-map": "true" }),
      );
      mountMindMap(drawer.querySelector("[data-map]"), {
        listing: listingDetail.listing,
        people: listingDetail.people ?? [],
      });
    } else {
      drawer.append(
        h("p", { class: "muted" }, "Select a role to see the outreach map."),
        h("button", { type: "button", class: "btn", onclick: closeDrawer }, "Close"),
      );
    }
    panel.append(drawer);
    drawerRoot.replaceChildren(panel);
  }

  function applyBar(listing) {
    const score = matchScore(listing);
    const bar = h(
      "footer",
      { class: "apply-bar" },
      h(
        "div",
        { class: "apply-bar-copy" },
        h("strong", {}, "Ready when you are"),
        h("p", { class: "muted" }, "Copy drafts and mark progress locally — Medici never applies for you."),
      ),
      h(
        "button",
        {
          type: "button",
          class: "btn btn-primary",
          onclick: () => {
            markApplied({
              listing_id: listing.id,
              title: listing.title,
              company: listing.company,
              score,
              marked_at: new Date().toISOString(),
            });
            applied = loadApplied();
            updateAppliedLabel();
            feed.redraw();
            openDrawer("applied");
          },
        },
        "Mark as applied",
      ),
    );
    return bar;
  }

  async function renderListing(id) {
    selectedId = id;
    feed.redraw?.();
    mainPane.replaceChildren(loading("Loading this role…"));
    editor?.destroy();
    editor = null;
    try {
      listingDetail = await api.listing(id);
    } catch (problem) {
      mainPane.replaceChildren(h("p", { class: "notice problem" }, problem.message));
      return;
    }
    const listing = listingDetail.listing;
    const score = matchScore(listing);
    const peopleHost = h("section", { class: `lane people-lane ${mobileLane === "people" ? "is-active" : ""}` });
    const resumeHost = h("section", { class: `lane resume-lane ${mobileLane === "resume" ? "is-active" : ""}` });
    const laneTabs = h(
      "div",
      { class: "lane-switcher", role: "tablist", "aria-label": "Workspace lanes" },
      h("button", {
        type: "button",
        class: "tab",
        role: "tab",
        "aria-selected": mobileLane === "people" ? "true" : "false",
        onclick: () => setLane("people"),
      }, "People"),
      h("button", {
        type: "button",
        class: "tab",
        role: "tab",
        "aria-selected": mobileLane === "resume" ? "true" : "false",
        onclick: () => setLane("resume"),
      }, "Resume"),
    );

    peopleLane = mountPeopleLane(peopleHost, {
      api,
      listingId: id,
      listing,
      onWrite: (personId) => {
        editor?.destroy();
        editor = importEditor(resumeHost, { listingId: id, personId, api });
      },
    });
    peopleLane.load(listingDetail);
    editor = importEditor(resumeHost, {
      listingId: id,
      personId: listingDetail.people?.[0]?.id ?? null,
      api,
    });

    mainPane.replaceChildren(
      h(
        "div",
        { class: "job-header" },
        h(
          "div",
          { class: "job-header-copy" },
          companyMonogram(listing.company, { size: "md" }),
          h(
            "div",
            {},
            h("h2", {}, `${listing.title} · ${listing.company}`),
            h(
              "p",
              {},
              listing.locations.join(" · ") || "Place not given",
              listing.url ? " · " : null,
              link(listing.url, "Original posting"),
            ),
          ),
        ),
        h("div", { class: "fit-cluster" }, fitGauge(score, { testId: "match-score" }), fitBreakdown(listing)),
      ),
      laneTabs,
      h("div", { class: "lanes" }, peopleHost, resumeHost),
      applyBar(listing),
    );
  }

  function setLane(lane) {
    mobileLane = lane;
    for (const section of mainPane.querySelectorAll(".lane")) {
      section.classList.toggle("is-active", section.classList.contains(`${lane}-lane`));
    }
    for (const tab of mainPane.querySelectorAll(".lane-switcher .tab")) {
      const people = tab.textContent === "People";
      tab.setAttribute("aria-selected", people === (lane === "people") ? "true" : "false");
    }
  }

  function openOverlay(mountFn) {
    overlay.hidden = false;
    const inner = h("div", { class: "overlay-head" });
    overlay.replaceChildren(inner);
    screen?.destroy?.();
    screen = mountFn(overlay, { api, go: (hash) => {
      overlay.hidden = true;
      screen?.destroy?.();
      screen = null;
      go(hash);
    } });
  }

  function route() {
    const { hash } = location;
    if (hash === shownHash) return;
    if (screen?.unsaved?.() && !confirm("Leave without saving your changes?")) {
      history.replaceState(null, "", shownHash || "#/");
      return;
    }
    screen?.destroy?.();
    overlay.hidden = true;
    shownHash = hash;

    if (hash === "#/add") {
      openOverlay((el, ctx) => mountPaste(el, ctx));
      return;
    }
    if (hash === "#/facts") {
      openOverlay((el, ctx) => mountFacts(el, ctx));
      return;
    }
    if (hash === "#/privacy") {
      openOverlay((el) => {
        mountPrivacy(el, {
          onClose: () => {
            overlay.hidden = true;
            go(selectedId ? `#/listing/${selectedId}` : "#/");
          },
        });
        return { destroy() {} };
      });
      return;
    }
    const match = /^#\/listing\/(\d+)$/.exec(hash);
    if (match) {
      renderListing(Number(match[1]));
      return;
    }
    selectedId = null;
    listingDetail = null;
    mainPane.replaceChildren(
      h(
        "div",
        { class: "job-header" },
        h("h2", {}, "Pick a role"),
        h("p", { class: "muted" }, "Choose an open role on the left, or paste a new posting."),
      ),
    );
  }

  window.addEventListener("hashchange", route);
  window.addEventListener("beforeunload", (event) => {
    if (screen?.unsaved?.() || editor?.unsaved?.()) event.preventDefault();
  });
  route();

  return {
    destroy() {
      feed.destroy();
      editor?.destroy();
      peopleLane?.destroy();
    },
  };
}