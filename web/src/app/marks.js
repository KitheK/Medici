// What you did with each role: saved it, and how far your application got. These marks hold
// listing numbers only, never people, and are dropped once their listing has left Medici, so they
// never outlive the 14 days. The time of your last visit is kept too, to count what is new.

const SAVED = "medici-saved";
const STAGES_KEY = "medici-stages";
const OLD_APPLIED = "medici-applied";
const VISIT = "medici-last-visit";

/** Application stages, in order. A role with no stage has not been applied to. */
export const STAGES = [
  ["applied", "Applied"],
  ["interviewing", "Interviewing"],
  ["offer", "Offer"],
  ["closed", "Closed"],
];
const KNOWN = new Set(STAGES.map(([key]) => key));

function load(store, key, fallback) {
  try {
    return JSON.parse(store?.getItem(key) ?? "null") ?? fallback;
  } catch {
    return fallback;
  }
}

function keep(store, key, value) {
  try {
    store?.setItem(key, JSON.stringify(value));
  } catch {
    // Storage can be blocked; the mark lasts until the page is closed.
  }
}

function readSaved(store) {
  const list = load(store, SAVED, []);
  return new Set(Array.isArray(list) ? list.filter(Number.isInteger) : []);
}

function readStages(store) {
  const stages = new Map();
  const raw = load(store, STAGES_KEY, {});
  if (raw && typeof raw === "object" && !Array.isArray(raw)) {
    for (const [id, stage] of Object.entries(raw)) {
      if (/^\d+$/.test(id) && KNOWN.has(stage)) stages.set(Number(id), stage);
    }
  }
  // Marks from before stages existed meant "Applied".
  const old = load(store, OLD_APPLIED, []);
  if (Array.isArray(old)) {
    for (const id of old.filter(Number.isInteger)) if (!stages.has(id)) stages.set(id, "applied");
  }
  return stages;
}

/**
 * Counts for the listings that are still open: saved roles, and applications still under way
 * (applied, interviewing or offer; closed ones are done). Marks on listings that have left
 * Medici are not counted.
 */
export function liveCounts(listings, marks) {
  let saved = 0;
  let active = 0;
  for (const { id } of listings) {
    if (marks.has("saved", id)) saved += 1;
    const stage = marks.stageOf(id);
    if (stage && stage !== "closed") active += 1;
  }
  return { saved, active };
}

export function createMarks(store = globalThis.localStorage) {
  const saved = readSaved(store);
  const stages = readStages(store);
  const lastVisit = load(store, VISIT, null);

  const writeSaved = () => keep(store, SAVED, [...saved]);
  const writeStages = () => {
    keep(store, STAGES_KEY, Object.fromEntries(stages));
    keep(store, OLD_APPLIED, []);
  };

  return {
    has: (kind, id) => (kind === "saved" ? saved.has(id) : stages.has(id)),
    count: (kind) => (kind === "saved" ? saved.size : stages.size),
    /** How many roles the Applications page lists: saved, with a stage, or both. */
    onBoard: () => new Set([...saved, ...stages.keys()]).size,
    toggle(kind, id) {
      if (kind === "saved") {
        if (saved.has(id)) saved.delete(id);
        else saved.add(id);
        writeSaved();
        return saved.has(id);
      }
      this.setStage(id, stages.has(id) ? null : "applied");
      return stages.has(id);
    },
    stageOf: (id) => stages.get(id) ?? null,
    setStage(id, stage) {
      if (stage && KNOWN.has(stage)) stages.set(id, stage);
      else stages.delete(id);
      writeStages();
    },
    /** Listing numbers by stage, for the Applications page. */
    byStage() {
      const groups = Object.fromEntries(STAGES.map(([key]) => [key, []]));
      for (const [id, stage] of stages) groups[stage].push(id);
      return groups;
    },
    /** When you last opened Medici before this visit, or null on the first visit. */
    lastVisit: () => (typeof lastVisit === "string" ? lastVisit : null),
    visited: (now) => keep(store, VISIT, now.toISOString()),
    /** Forget marks on listings that are no longer live. */
    keepOnly(liveIds) {
      const live = new Set(liveIds);
      const goneSaved = [...saved].filter((id) => !live.has(id));
      goneSaved.forEach((id) => saved.delete(id));
      if (goneSaved.length) writeSaved();
      const goneStages = [...stages.keys()].filter((id) => !live.has(id));
      goneStages.forEach((id) => stages.delete(id));
      if (goneStages.length) writeStages();
    },
  };
}
