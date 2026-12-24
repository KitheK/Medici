// Add, replace, test and remove keys. A key never stays in the page after it is saved (E15-7).

export const ready = false;

export function mount() {
  return { unsaved: () => false, destroy() {} };
}
