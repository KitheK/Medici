// One listing: its contacts, then the drafts.

import { daysLeft, postedOrAdded } from "../app/dates.js";
import { failed, h, link, loading, wait, word } from "../app/dom.js";
import { createMarks, STAGES } from "../app/marks.js";
import { companyMonogram } from "../app/monogram.js";
import { icon } from "../app/icons.js";
import { ring } from "../app/ring.js";
import { legalFooter } from "../legal/links.js";
import { mountMindMap } from "../map/index.js";
import { toProfile } from "../profile/link.js";
import { personCard } from "./card.js";
import { countSkills, fitPanel, fitProblem, nothingToCompare } from "./fit.js";

const importEditor = async () => (await import("../editor/index.js")).mountEditor;

const LIFETIME = 14;
const MOST_PEOPLE = 3;
// One column, as in styles/app.css. Without matchMedia both parts simply show.
const onePhoneColumn = () => globalThis.matchMedia?.("(max-width: 56rem)") ?? null;

const barStep = (value, total) =>
  total > 0 ? Math.round((Math.min(Math.max(value, 0), total) / total) * 20) : 0;

function metricBar(label, iconName, value, total, { tone = "accent" } = {}) {
  return h(
    "div",
    { class: "bar-row" },
    h("span", { class: "bar-name with-icon" }, icon(iconName), label),
    h(
      "span",
      { class: `bar tone-${tone}`, "data-step": String(barStep(value, total)), "aria-hidden": "true" },
      h("span", {}),
    ),
    h("span", { class: "bar-value" }, `${value} of ${total}`),
  );
}

const OVERLAP_ICON = { strong: "have", good: "yes", warn: "caution" };

/**
 * A Save button. The page has two (in the header and beside the stage), so every button for the
 * listing is kept in `savers` by where it sits, and a click redraws them all. The button that names
 * the stage is kept there too.
 */
function saveToggle(listing, marks, onMark, savers, where) {
  const control = h("button", { type: "button", class: "quiet small bookmark-btn" });
  const draw = () => {
    const on = marks.has("saved", listing.id);
    control.classList.toggle("is-on", on);
    control.replaceChildren(icon("saved", { filled: on }), word(on ? "Saved" : "Save"));
    control.setAttribute("aria-pressed", on ? "true" : "false");
    control.setAttribute("aria-label", on ? `Saved — ${listing.title}` : `Save ${listing.title}`);
  };
  control.addEventListener("click", () => {
    marks.toggle("saved", listing.id);
    onMark?.("saved", listing.id);
    for (const redraw of savers.values()) redraw();
    control.classList.remove("bookmark-pop");
    void control.offsetWidth;
    control.classList.add("bookmark-pop");
  });
  savers.set(where, draw);
  draw();
  return control;
}

/**
 * How much of what the posting names is in your profile, in three plain words. It describes the
 * overlap of words, not your chances.
 */
export function overlap(have, named) {
  if (named === 0) return null;
  const share = have / named;
  if (share >= 2 / 3) return { tone: "strong", label: "Strong overlap" };
  if (share >= 1 / 3) return { tone: "good", label: "Some overlap" };
  return { tone: "warn", label: "Little overlap" };
}

/** Counted facts about this role. Each says what it counts; none is a prediction. */
function tally(listing, people, match) {
  const known = match.named > 0;
  const level = known ? overlap(match.have, match.named) : null;
  return h(
    "div",
    { class: "tally" },
    known
      ? h(
          "div",
          { class: `verdict tone-${level.tone}` },
          ring(match.have, match.named, {
            text: `${match.have}/${match.named}`,
            label: `${match.have} of ${match.named} skills in the posting are in your profile`,
            size: "lg",
            tone: level.tone,
          }),
          h("strong", { class: "with-icon" }, icon(OVERLAP_ICON[level.tone]), level.label),
          h("span", { class: "muted" }, "of skills named"),
        )
      : ring(listing.days_left, LIFETIME, { label: daysLeft(listing.days_left), size: "lg" }),
    h(
      "div",
      { class: "bars" },
      known
        ? metricBar("Skills you have", "have", match.have, match.named, { tone: level.tone })
        : null,
      metricBar("People found", "people", Math.min(people.length, MOST_PEOPLE), MOST_PEOPLE, {
        tone: people.length >= MOST_PEOPLE ? "strong" : people.length ? "good" : "warn",
      }),
      metricBar("Days left here", "time", listing.days_left, LIFETIME, {
        tone: listing.days_left <= 3 ? "warn" : "strong",
      }),
    ),
  );
}

const stageName = (listing, marks) =>
  STAGE_SEGMENTS.find(([key]) => key === (marks.stageOf?.(listing.id) ?? ""))[1];

/** On a phone the stage picker is at the end of a long page: this goes there. */
function stageJump(listing, marks, savers, toStage) {
  const control = h("button", { type: "button", class: "quiet small stage-jump", onclick: toStage });
  const draw = () => control.replaceChildren(icon("board"), `Stage: ${stageName(listing, marks)}`);
  savers.set("jump", draw);
  draw();
  return control;
}

function listingHead(listing, now, { marks, onMark, people, match, savers, toStage }) {
  return h(
    "header",
    { class: "listing-head" },
    h(
      "div",
      { class: "listing-title" },
      companyMonogram(listing.company, { size: "md", id: listing.id }),
      h(
        "div",
        {},
        h("p", { class: "eyebrow" }, listing.company),
        h("h1", { tabindex: "-1" }, listing.title),
        h(
          "p",
          { class: "facts-line" },
          h("span", {}, icon("place"), listing.locations.join(" \u00b7 ") || "Place not given"),
          h("span", {}, icon("posted"), postedOrAdded(listing, now)),
          h(
            "span",
            { class: listing.days_left <= 3 ? "urgent tag-live-warn" : "" },
            icon(listing.days_left <= 3 ? "ending" : "time"),
            daysLeft(listing.days_left),
          ),
          link(listing.url, ["Original posting", icon("external")]),
        ),
        h(
          "div",
          { class: "actions" },
          saveToggle(listing, marks, onMark, savers, "head"),
          stageJump(listing, marks, savers, toStage),
        ),
      ),
    ),
    tally(listing, people, match),
  );
}

const STAGE_SEGMENTS = [
  ["", "Not applied", "lack"],
  ...STAGES.map(([key, name]) => [key, name, key]),
];

/** The bar along the bottom: where your application stands. Medici never applies for you. */
function stageBar(listing, marks, onMark, savers) {
  const said = h("p", { class: "status", role: "status" });
  const picker = h("div", { class: "stage-segments", role: "radiogroup", "aria-labelledby": `stage-label-${listing.id}` });
  const labelId = `stage-label-${listing.id}`;

  function pick(value, { focus = false } = {}) {
    marks.setStage(listing.id, value || null);
    onMark?.("stage", listing.id);
    said.textContent = value ? "Saved on this computer." : "";
    draw();
    for (const redraw of savers.values()) redraw();
    if (focus) picker.childNodes[STAGE_SEGMENTS.findIndex(([key]) => key === value)]?.focus();
  }

  // One radio group: Tab reaches the chosen stage, the arrow keys (and Home, End) move the choice.
  const KEYS = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };
  function onKey(event) {
    const current = STAGE_SEGMENTS.findIndex(([key]) => key === (marks.stageOf?.(listing.id) ?? ""));
    const last = STAGE_SEGMENTS.length - 1;
    let next = null;
    if (event.key in KEYS) next = (current + KEYS[event.key] + STAGE_SEGMENTS.length) % STAGE_SEGMENTS.length;
    if (event.key === "Home") next = 0;
    if (event.key === "End") next = last;
    if (next === null) return;
    event.preventDefault();
    pick(STAGE_SEGMENTS[next][0], { focus: true });
  }
  picker.addEventListener("keydown", onKey);

  function draw() {
    const current = marks.stageOf?.(listing.id) ?? "";
    picker.replaceChildren(
      ...STAGE_SEGMENTS.map(([value, name, iconName]) => {
        const on = current === value;
        return h(
          "button",
          {
            type: "button",
            role: "radio",
            class: on ? "stage-seg is-on" : "stage-seg",
            "aria-checked": on ? "true" : "false",
            tabindex: on ? "0" : "-1",
            onclick: () => pick(value, { focus: true }),
          },
          icon(iconName),
          name,
        );
      }),
    );
  }

  draw();

  const el = h(
    "div",
    { class: "stage-bar" },
    h(
      "div",
      {},
      h("strong", { class: "with-icon" }, icon("applied"), "Ready when you are"),
      h(
        "p",
        { class: "muted with-icon" },
        icon("lock"),
        "Copy the drafts and apply on the company's site. Medici never applies for you.",
      ),
    ),
    h("div", { class: "actions" }, saveToggle(listing, marks, onMark, savers, "bar")),
    h(
      "div",
      { class: "stage-picker" },
      h("p", { id: labelId, class: "stage-picker-label with-icon" }, icon("board"), "Your application"),
      picker,
      said,
    ),
  );
  const chosen = () => STAGE_SEGMENTS.findIndex(([key]) => key === (marks.stageOf?.(listing.id) ?? ""));
  return { el, focus: () => picker.childNodes[chosen()].focus({ preventScroll: true }) };
}

function descriptionPanel(listing) {
  if (listing.description_left_out) {
    return h(
      "p",
      { class: "notice description-left-out" },
      "Medici did not keep this job's description, because it mentions someone who asked not to appear in Medici. You can read it at the ",
      link(listing.url, "original posting") ?? "original posting",
      ".",
    );
  }
  if (!listing.description) return null;
  const preview = listing.description.split("\n").find((line) => line.trim()) ?? "";
  const clipped = preview.length > 110 ? `${preview.slice(0, 107)}…` : preview;
  return h(
    "details",
    { class: "panel description description-card" },
    h(
      "summary",
      { class: "description-summary" },
      icon("chevronDown"),
      icon("resume"),
      h("span", { class: "summary-text" }, "Job description"),
      h("span", { class: "description-preview muted" }, clipped),
    ),
    h("p", { class: "prose" }, listing.description),
  );
}

/**
 * On a phone, the two parts of a role become tabs. Wider, they stand side by side with no tabs, so
 * their tab roles go too. `parts` holds [name, icon, element] for each.
 */
function roleTabs(parts, id, phone) {
  let chosen = 0;
  const tabs = parts.map(([name, iconName, panel], index) => {
    panel.setAttribute("id", `role-panel-${id}-${index}`);
    return h(
      "button",
      {
        type: "button",
        role: "tab",
        class: "role-tab",
        id: `role-tab-${id}-${index}`,
        "aria-controls": `role-panel-${id}-${index}`,
        onclick: () => open(index),
      },
      icon(iconName),
      word(name),
    );
  });
  const el = h("div", { class: "role-tabs", role: "tablist", "aria-label": "This role" }, tabs);

  function draw() {
    const narrow = Boolean(phone?.matches);
    el.hidden = !narrow;
    parts.forEach(([, , panel], index) => {
      const on = index === chosen;
      tabs[index].setAttribute("aria-selected", on ? "true" : "false");
      tabs[index].setAttribute("tabindex", on ? "0" : "-1");
      panel.hidden = narrow && !on;
      if (narrow) {
        panel.setAttribute("role", "tabpanel");
        panel.setAttribute("aria-labelledby", `role-tab-${id}-${index}`);
      } else {
        panel.removeAttribute("role");
        panel.removeAttribute("aria-labelledby");
      }
    });
  }

  function open(index) {
    chosen = index;
    draw();
    // The tabs stay in reach while a part scrolls. The next part starts at its top all the same.
    const panel = parts[index][2];
    if (phone?.matches && panel.getBoundingClientRect?.().top < 0) panel.scrollIntoView({ block: "start" });
  }

  el.addEventListener("keydown", (event) => {
    const last = parts.length - 1;
    const next = {
      ArrowRight: chosen === last ? 0 : chosen + 1,
      ArrowLeft: chosen === 0 ? last : chosen - 1,
      Home: 0,
      End: last,
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    open(next);
    tabs[next].focus();
  });
  phone?.addEventListener("change", draw);
  draw();
  return { el, open, destroy: () => phone?.removeEventListener("change", draw) };
}

const DRAFTS_TAB = 2; // Drafts & resume

export function mountListing(
  element,
  {
    api,
    id,
    now = () => new Date(),
    poll = () => wait(3000),
    copy = (text) => navigator.clipboard.writeText(text),
    loadEditor = importEditor,
    marks = createMarks(),
    onMark,
    onPeople,
    loadProfile = async () => null,
    phone = onePhoneColumn(),
    layout = "page",
  },
) {
  let alive = true;
  let tabs = null;
  let people = [];
  let editor = null;
  let mountEditor = null;

  const back = h("p", { class: "back" }, h("a", { href: "#/" }, icon("back"), "All listings"));
  let listing = null;
  let match = countSkills(null);
  const head = h("div", { class: "head-slot" });
  const savers = new Map();
  const map = h("details", { class: "map", hidden: true });
  let bar = null;

  function toStage() {
    bar?.el.scrollIntoView({ block: "center" });
    bar?.focus();
  }

  function drawHead() {
    if (!listing) return;
    head.replaceChildren(listingHead(listing, now(), { marks, onMark, people, match, savers, toStage }));
  }
  const news = h("div", { role: "status" });
  const cards = h("div", { class: "cards" });
  const peopleIntro = h("p", { class: "muted people-intro" });
  const find = h("button", { type: "button", onclick: research });
  const drafts = h("section", { class: "drafts", "aria-label": "Drafts", tabindex: "-1" });
  let contactsSearched = false;

  function findButton({ busy = false, searched = people.length > 0 } = {}) {
    find.disabled = busy;
    find.replaceChildren(
      icon(searched ? "refresh" : "search"),
      busy ? "Looking…" : searched ? "Look again" : "Find contacts",
    );
    const kind = people.length ? "quiet" : "main";
    find.setAttribute("class", busy ? `${kind} is-spinning` : kind);
  }

  function drawPeople(noteFor = null, note = "") {
    const made = people.map((person) => [
      person.id,
      personCard(person, actionsFor(person), { note: person.id === noteFor ? note : "" }),
    ]);
    cards.replaceChildren(...made.map(([, card]) => card.el));
    drawMap();
    drawHead();
    made.find(([personId]) => personId === noteFor)?.[1].focus();
  }

  function drawMap() {
    map.hidden = people.length === 0;
    if (map.hidden || !listing) return;
    const graph = h("div", {});
    map.replaceChildren(h("summary", {}, icon("map"), "Map of who is who"), graph);
    mountMindMap(graph, { listing, people });
  }

  function actionsFor(person) {
    return {
      copy: async (address) => {
        try {
          await copy(address);
        } catch {
          throw new Error("Your browser did not allow copying. Select the address instead.");
        }
      },
      mark: async (status) => {
        const { person: next } = await api.markGuess(person.id, status);
        people = people.map((other) => (other.id === next.id ? next : other));
        const tryNext = status === "wrong" && next.email;
        drawPeople(next.id, tryNext ? "Marked as wrong. Try this one next." : "");
      },
      save: async () => {
        await api.savePerson(person.id);
        people = people.map((other) => (other.id === person.id ? { ...other, saved: true } : other));
        drawPeople(person.id, "Saved to this computer.");
      },
      remove: async () => {
        await api.optOut(person.id);
        people = people.filter((other) => other.id !== person.id);
        drawPeople();
        drawPeopleIntro();
        onPeople?.(id, people.length);
        findButton();
        news.replaceChildren(h("p", { class: "notice" }, "Removed."));
        find.focus();
        await openEditor(people[0]?.id ?? null);
      },
      write: async () => {
        await openEditor(person.id);
        tabs?.open(DRAFTS_TAB);
        drafts.scrollIntoView({ block: "start" });
        drafts.focus({ preventScroll: true });
      },
    };
  }

  async function openEditor(personId) {
    await editor?.flush();
    if (!alive || !mountEditor) return;
    editor?.destroy();
    drafts.replaceChildren();
    editor = mountEditor(drafts, {
      listingId: id,
      personId,
      api,
      contactsSearched: () => contactsSearched,
    });
  }

  function searching() {
    findButton({ busy: true });
    news.replaceChildren(
      loading("Looking for a recruiter and two team members. This can take a few minutes."),
    );
  }

  function drawPeopleIntro() {
    if (people.length) {
      peopleIntro.replaceChildren();
      return;
    }
    if (!contactsSearched) {
      peopleIntro.replaceChildren(
        "Medici looks for one recruiter and two team members on public pages, keeps a short quoted proof, and labels every email guess unverified.",
      );
      return;
    }
    peopleIntro.replaceChildren(
      "Nobody found. The company may not name people publicly, or the search could not read an answer. Try Look again, or check the original posting for a contact.",
    );
  }

  async function show(data) {
    people = data.people;
    contactsSearched = true;
    news.replaceChildren();
    findButton({ searched: true });
    drawPeopleIntro();
    drawPeople();
    onPeople?.(id, people.length);
    await openEditor(people[0]?.id ?? null);
  }

  function searchFailed(problem) {
    if (!alive) return;
    findButton();
    const said = [h("p", {}, problem.message), toProfile(problem)];
    news.replaceChildren(h("div", { class: "notice problem", role: "alert" }, said));
  }

  async function research() {
    searching();
    try {
      await editor?.flush();
      const data = await api.research(id);
      if (alive) await show(data);
    } catch (problem) {
      if (problem.code === "already_running") await follow();
      else searchFailed(problem);
    }
  }

  /** Wait for a search that is already running, for example one started before a reload. */
  async function follow() {
    searching();
    try {
      let data = { researching: true };
      while (data.researching) {
        await poll();
        if (!alive) return;
        data = await api.listing(id);
      }
      if (alive) await show(data);
    } catch (problem) {
      searchFailed(problem);
    }
  }

  async function load() {
    element.replaceChildren(back, loading("Loading this role…"));
    let data;
    try {
      data = await api.listing(id);
    } catch (problem) {
      if (alive) element.replaceChildren(back, failed(problem.message, load));
      return;
    }
    mountEditor ??= await loadEditor().catch(() => null);
    // Without the profile the panel still shows each level; only the words of your points are missing.
    const profile = await loadProfile().catch(() => null);
    const fit = nothingToCompare(profile)
      ? { problem: { code: "facts_needed" } }
      : await api.fit(id).catch((problem) => ({ problem }));
    if (!alive) return;
    people = data.people;
    contactsSearched = people.length > 0;
    listing = data.listing;
    match = countSkills(fit);
    findButton();
    drawHead();
    const peoplePart = h(
      "section",
      { class: "lane lane-people", "aria-label": "People to contact" },
      h(
        "div",
        { class: "section-head" },
        h(
          "div",
          { class: "section-titles" },
          h("p", { class: "eyebrow with-icon" }, icon("people"), "Insider connections"),
          h("h2", { class: "with-icon" }, icon("recruiter"), "People & proof"),
          peopleIntro,
        ),
        find,
      ),
      news,
      cards,
      map,
    );
    drawPeopleIntro();
    const overviewPart = h(
      "section",
      { class: "lane lane-fit", "aria-label": "Overview and fit" },
      fit.problem ? fitProblem(fit.problem) : fitPanel(fit, { profile, listing }),
      descriptionPanel(listing),
    );
    const draftsPart = h("section", { class: "lane lane-drafts", "aria-label": "Drafts and resume" }, drafts);
    const parts = [
      ["Overview & fit", "match", overviewPart],
      ["People & proof", "people", peoplePart],
      ["Drafts & resume", "draft", draftsPart],
    ];
    tabs = roleTabs(parts, id, phone);
    bar = stageBar(listing, marks, onMark, savers);
    const backControl =
      layout === "board"
        ? h(
            "p",
            { class: "back board-back" },
            h("a", { href: "#/", class: "quiet small with-icon board-back-link" }, icon("back"), "Back to jobs"),
          )
        : back;
    element.replaceChildren(
      backControl,
      head,
      tabs.el,
      h(
        "div",
        { class: "role-layout-shell" },
        h("div", { class: `lanes role-layout layout-${layout}` }, overviewPart, peoplePart, draftsPart),
      ),
      bar.el,
      legalFooter(),
    );
    element.classList.toggle("detail-board", layout === "board");
    drawPeople();
    await openEditor(people[0]?.id ?? null);
    if (data.researching) await follow();
  }

  load();
  return {
    unsaved: () => editor?.unsaved?.() ?? false,
    destroy() {
      alive = false;
      tabs?.destroy();
      editor?.flush();
      editor?.destroy();
    },
  };
}
