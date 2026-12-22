// Light or dark. Follows the computer until the user picks one; the pick is kept in this browser.

const KEY = "medici-theme";

export function loadTheme() {
  try {
    const value = globalThis.localStorage?.getItem(KEY);
    if (value === "light" || value === "dark") return value;
  } catch {
    // Storage can be blocked; the computer's setting still applies.
  }
  return globalThis.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function saveTheme(mode) {
  try {
    globalThis.localStorage?.setItem(KEY, mode);
  } catch {
    // Nothing to do: the choice lasts until the page is closed.
  }
}

export function applyTheme(mode) {
  document.documentElement.dataset.theme = mode;
}
