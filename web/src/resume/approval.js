// Changed bullets, side by side: your words from your profile, and the draft's. Accept or reject each.
// Nothing goes on to the editor, or out as a PDF, until every changed bullet is decided.

import { h, plural } from "../app/dom.js";
import { icon } from "../app/icons.js";

// Resume sections with bullets, and the profile section each one is written from.
const SOURCES = [
  { section: "experience", profile: "experience", name: "employer", profileName: "name", what: "Experience" },
  { section: "projects", profile: "projects", name: "name", profileName: "name", what: "Project" },
];

const fold = (value) => String(value ?? "").toLowerCase().replace(/\s+/g, " ").trim();
// Words too common to say two bullets are about the same thing.
const COMMON = new Set(
  "a an and as at by for from in into of on or our the to with was were".split(" "),
);
// Below this share of words in common, a drafted bullet is treated as new, not as a rewording.
const SAME_THING = 0.25;
const words = (value) =>
  new Set((fold(value).match(/[\p{L}\p{N}+#]+/gu) ?? []).filter((word) => !COMMON.has(word)));

/** How alike two bullets are, from 0 to 1, by the words they share. */
function likeness(a, b) {
  const left = words(a);
  const right = words(b);
  if (!left.size || !right.size) return 0;
  let shared = 0;
  for (const word of left) if (right.has(word)) shared += 1;
  return shared / Math.max(left.size, right.size);
}

/**
 * Every drafted bullet that is not word for word one of your own, with the bullet of yours it
 * most likely came from (or null when it shares no words with any).
 * Each change is `{ section, entry, bullet, where, original, draft }`; `entry` and `bullet` index
 * into the resume.
 */
export function changedBullets(profile, resume) {
  const changes = [];
  for (const source of SOURCES) {
    const entries = resume?.[source.section] ?? [];
    entries.forEach((entry, entryIndex) => {
      const own = (profile?.[source.profile] ?? []).find(
        (item) => fold(item[source.profileName]) === fold(entry[source.name]),
      );
      const originals = (own?.bullets ?? []).filter((bullet) => fold(bullet));
      const drafted = new Set((entry.bullets ?? []).map(fold));
      // An original kept word for word is not free to pair with another bullet.
      const used = new Set(
        originals.flatMap((original, index) => (drafted.has(fold(original)) ? [index] : [])),
      );
      const exact = new Set(originals.map(fold));
      (entry.bullets ?? []).forEach((draft, bulletIndex) => {
        if (exact.has(fold(draft))) return;
        let best = null;
        let bestScore = SAME_THING - Number.EPSILON;
        originals.forEach((original, index) => {
          const score = likeness(original, draft);
          if (!used.has(index) && score > bestScore) [best, bestScore] = [index, score];
        });
        if (best !== null) used.add(best);
        changes.push({
          section: source.section,
          entry: entryIndex,
          bullet: bulletIndex,
          where: `${source.what}: ${entry[source.name] || "untitled"}`,
          original: best === null ? null : originals[best],
          draft,
        });
      });
    });
  }
  return changes;
}

/**
 * The resume with each decision applied: an accepted bullet stays as drafted, a rejected one goes
 * back to your words, or is left out when there were none. Throws if any change is undecided.
 */
export function applyDecisions(resume, changes, decisions) {
  const out = structuredClone(resume);
  const dropped = new Set();
  changes.forEach((change, index) => {
    const decision = decisions[index];
    if (decision !== "accept" && decision !== "reject") {
      throw new Error("every changed bullet must be accepted or rejected first");
    }
    if (decision === "accept") return;
    const bullets = out[change.section][change.entry].bullets;
    if (change.original === null) dropped.add(`${change.section}:${change.entry}:${change.bullet}`);
    else bullets[change.bullet] = change.original;
  });
  for (const section of new Set(changes.map((change) => change.section))) {
    out[section].forEach((entry, entryIndex) => {
      entry.bullets = (entry.bullets ?? []).filter(
        (_bullet, bulletIndex) => !dropped.has(`${section}:${entryIndex}:${bulletIndex}`),
      );
    });
  }
  return out;
}

/**
 * The approval screen. `onDone(resume)` gets the resume with every decision applied; it is called
 * only once every change is decided. Returns `{ el, changes }`.
 */
export function approvalScreen({ profile, resume, onDone }) {
  const changes = changedBullets(profile, resume);
  const decisions = changes.map(() => null);
  const count = h("p", { class: "approval-count", role: "status", "aria-live": "polite" });
  const finish = h(
    "button",
    { type: "button", class: "main with-icon", onclick: done },
    icon("check"),
    "Use these bullets",
  );
  const rows = changes.map((change, index) => row(change, index));

  function decide(index, decision) {
    decisions[index] = decision;
    rows[index].mark(decision);
    update();
  }

  function update() {
    const left = decisions.filter((decision) => decision === null).length;
    finish.disabled = left > 0;
    count.textContent = left
      ? `${plural(left, "changed bullet")} still to decide. Nothing is used until all are decided.`
      : "All decided.";
  }

  function done() {
    if (decisions.includes(null)) return;
    onDone(applyDecisions(resume, changes, decisions));
  }

  function row(change, index) {
    const label = `bullet ${index + 1}`;
    const choice = (decision, text, shape) =>
      h(
        "button",
        {
          type: "button",
          class: "quiet small with-icon",
          "aria-pressed": "false",
          "aria-label": `${text} ${label}`,
          onclick: () => decide(index, decision),
        },
        icon(shape),
        text,
      );
    const accept = choice("accept", "Accept", "check");
    const reject = choice("reject", "Reject", "no");
    const state = h("p", { class: "approval-state muted" });
    const el = h(
      "li",
      { class: "approval-row" },
      h("p", { class: "eyebrow" }, change.where),
      h(
        "div",
        { class: "approval-pair" },
        h(
          "div",
          { class: "approval-side" },
          h("p", { class: "approval-label" }, "Your profile"),
          change.original === null
            ? h("p", { class: "muted" }, "Not in your profile. Rejecting leaves it out.")
            : h("p", {}, change.original),
        ),
        h(
          "div",
          { class: "approval-side is-draft" },
          h("p", { class: "approval-label" }, "Draft"),
          h("p", {}, change.draft),
        ),
      ),
      h("div", { class: "actions" }, accept, reject, state),
    );
    return {
      el,
      mark(decision) {
        accept.setAttribute("aria-pressed", String(decision === "accept"));
        reject.setAttribute("aria-pressed", String(decision === "reject"));
        state.textContent =
          decision === "accept"
            ? "The draft's words will be used."
            : change.original === null
              ? "This bullet will be left out."
              : "Your words will be used.";
      },
    };
  }

  update();
  const el = h(
    "section",
    { class: "approval", "aria-labelledby": "approval-heading" },
    h("h3", { id: "approval-heading" }, "Check the changed bullets"),
    h(
      "p",
      { class: "muted" },
      "The draft reworded some of your bullets. Accept the draft's words or keep your own, one by one.",
    ),
    h("ol", { class: "approval-list" }, ...rows.map((item) => item.el)),
    count,
    h("div", { class: "actions" }, finish),
  );
  return { el, changes };
}
