import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { chosenTheme, followTheme, loadTheme, useTheme, watchTheme } from "../../src/app/theme.js";
import { installDom } from "../support/dom.js";

let kept;
let dark;
let shown;
beforeEach(() => {
  installDom();
  document.documentElement.dataset = {};
  kept = new Map();
  dark = false;
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: {
      getItem: (key) => kept.get(key) ?? null,
      setItem: (key, value) => kept.set(key, value),
      removeItem: (key) => kept.delete(key),
    },
  });
  globalThis.matchMedia = () => ({ matches: dark });
  shown = null;
  watchTheme((mode) => (shown = mode));
});
const inUse = () => {
  assert.equal(document.documentElement.dataset.theme, shown, "the button's words match the colours");
  return shown;
};

test("the computer's setting is used until something is chosen", () => {
  assert.equal(inUse(), "light");
  dark = true;
  assert.equal(loadTheme(), "dark");
});

test("the theme saved in the profile applies when Medici opens, and at once the next time", () => {
  useTheme("dark", "start");
  assert.equal(inUse(), "dark");
  assert.equal(loadTheme(), "dark");
  useTheme("system", "start");
  assert.equal(inUse(), "light");
});

test("the button's choice stays in this browser when a saved theme arrives", () => {
  useTheme("light", "button");
  useTheme("dark", "start");
  assert.equal(inUse(), "light");
  assert.equal(loadTheme(), "light");
});

test("saving a theme in Preferences replaces the button's choice, also with the computer's", () => {
  useTheme("light", "button");
  useTheme("dark", "preferences");
  assert.equal(inUse(), "dark");
  useTheme("system", "preferences");
  assert.equal(inUse(), "light");
  assert.equal(kept.size, 0);
});

test("with storage blocked the button still works", () => {
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    get() {
      throw new Error("blocked");
    },
  });
  useTheme("dark", "button");
  assert.equal(inUse(), "dark");
});

test("the button's choice can be read, until Preferences replaces it", () => {
  assert.equal(chosenTheme(), null);
  useTheme("dark", "button");
  assert.equal(chosenTheme(), "dark");
  useTheme("dark", "preferences");
  assert.equal(chosenTheme(), null);
});

test("someone who stops following is not told again", () => {
  const told = [];
  const stop = followTheme((mode) => told.push(mode));
  useTheme("light", "button");
  stop();
  useTheme("dark", "button");
  assert.deepEqual(told, ["light"]);
});
