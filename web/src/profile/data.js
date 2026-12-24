// What Medici holds about you: counts, download and delete (E15-7).

export const ready = false;

export function mount() {
  return { unsaved: () => false, destroy() {} };
}
