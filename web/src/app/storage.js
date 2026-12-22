const KEYS = {
  saved: "medici-saved-listings",
  applied: "medici-applied-listings",
  notes: "medici-contact-notes",
  outreach: "medici-outreach-status",
};

function read(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function write(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* ignore */
  }
}

export function loadSavedIds() {
  return read(KEYS.saved, []);
}

export function toggleSaved(id) {
  const set = new Set(loadSavedIds());
  if (set.has(id)) set.delete(id);
  else set.add(id);
  const list = [...set];
  write(KEYS.saved, list);
  return list;
}

export function loadApplied() {
  return read(KEYS.applied, []);
}

export function markApplied(record) {
  const list = loadApplied().filter((item) => item.listing_id !== record.listing_id);
  list.unshift(record);
  write(KEYS.applied, list);
  return list;
}

export function loadNotes() {
  return read(KEYS.notes, {});
}

export function saveNote(personId, text) {
  const notes = loadNotes();
  if (text.trim()) notes[personId] = text;
  else delete notes[personId];
  write(KEYS.notes, notes);
  return notes;
}

export function loadOutreach() {
  return read(KEYS.outreach, {});
}

export function saveOutreach(personId, status) {
  const map = loadOutreach();
  map[personId] = status;
  write(KEYS.outreach, map);
  return map;
}