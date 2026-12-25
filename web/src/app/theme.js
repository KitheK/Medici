// Light or dark. The button at the top is for this browser only and comes first; then the theme saved
// in Preferences; then the computer's own setting.

const CHOSEN = "medici-theme"; // from the button
const SAVED = "medici-theme-saved"; // from Preferences, kept here so the page opens in it at once
const watching = new Set();

function read(key) {
  try {
    const value = globalThis.localStorage?.getItem(key);
    return value === "light" || value === "dark" ? value : null;
  } catch {
    return null; // Storage can be blocked; the computer's setting still applies.
  }
}

function keep(key, mode) {
  try {
    if (mode) globalThis.localStorage?.setItem(key, mode);
    else globalThis.localStorage?.removeItem(key);
  } catch {
    // Nothing to do: the choice lasts until the page is closed.
  }
}

export function loadTheme() {
  const computer = () =>
    globalThis.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  return read(CHOSEN) ?? read(SAVED) ?? computer();
}

/** What the button at the top chose in this browser, or null when it was not used. */
export const chosenTheme = () => read(CHOSEN);

function show(mode) {
  document.documentElement.dataset.theme = mode;
  for (const told of watching) told(mode);
}

/** Tell `told` which theme is shown whenever it changes. Returns a function that stops this. */
export function followTheme(told) {
  watching.add(told);
  return () => watching.delete(told);
}

/** The same, starting with the theme now: this puts it on the page. */
export function watchTheme(told) {
  followTheme(told);
  show(loadTheme());
}

/**
 * Use a theme: "light", "dark" or, from Preferences, "system". `from` is "button", "preferences"
 * (just saved here, so it replaces the button's choice) or "start" (saved earlier, maybe elsewhere).
 */
export function useTheme(mode, from) {
  if (from === "button") {
    keep(CHOSEN, mode);
    show(mode);
    return;
  }
  keep(SAVED, mode === "system" ? null : mode);
  if (from === "preferences") keep(CHOSEN, null);
  const known = read(CHOSEN) ?? (mode === "system" ? null : mode);
  show(known ?? loadTheme());
}
