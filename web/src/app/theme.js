const KEY = "medici-theme";

export function loadTheme() {
  try {
    const value = localStorage.getItem(KEY);
    if (value === "light" || value === "dark") return value;
  } catch {
    /* localStorage may be blocked */
  }
  return "light";
}

export function saveTheme(mode) {
  try {
    localStorage.setItem(KEY, mode);
  } catch {
    /* ignore */
  }
}

export function applyTheme(mode) {
  document.documentElement.dataset.theme = mode;
}