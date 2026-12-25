// The address after # that belongs to what is shown.

const MOVED = { "#/facts": "#/profile" };

/** `hash` if one of `screens` (patterns) knows it; else where it went, or Roles. */
export function rightAddress(hash, screens) {
  if (Object.hasOwn(MOVED, hash)) return MOVED[hash];
  return screens.some((pattern) => pattern.test(hash)) ? hash : "#/";
}
