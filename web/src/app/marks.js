// "Saved" and "Applied" marks on listings. They hold listing numbers only, never people, and are
// dropped once their listing has left Medici, so they never outlive the 14 days.

const KEYS = { saved: "medici-saved", applied: "medici-applied" };

function read(kind, store) {
  try {
    const list = JSON.parse(store?.getItem(KEYS[kind]) ?? "[]");
    return new Set(Array.isArray(list) ? list.filter(Number.isInteger) : []);
  } catch {
    return new Set();
  }
}

function write(kind, ids, store) {
  try {
    store?.setItem(KEYS[kind], JSON.stringify([...ids]));
  } catch {
    // Storage can be blocked; the mark lasts until the page is closed.
  }
}

export function createMarks(store = globalThis.localStorage) {
  const sets = { saved: read("saved", store), applied: read("applied", store) };
  return {
    has: (kind, id) => sets[kind].has(id),
    count: (kind) => sets[kind].size,
    toggle(kind, id) {
      if (sets[kind].has(id)) sets[kind].delete(id);
      else sets[kind].add(id);
      write(kind, sets[kind], store);
      return sets[kind].has(id);
    },
    /** Forget marks on listings that are no longer live. */
    keepOnly(liveIds) {
      const live = new Set(liveIds);
      for (const kind of Object.keys(sets)) {
        const kept = new Set([...sets[kind]].filter((id) => live.has(id)));
        if (kept.size !== sets[kind].size) {
          sets[kind] = kept;
          write(kind, kept, store);
        }
      }
    },
  };
}
