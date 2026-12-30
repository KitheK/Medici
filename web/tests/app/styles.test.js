// The page itself scrolls, so the wheel works wherever the pointer is.
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";

const web = new URL("../../", import.meta.url);
const sheet = (name) => readFileSync(new URL(`styles/${name}`, web), "utf8");
const names = readdirSync(new URL("styles/", web)).filter((name) => name.endsWith(".css"));

test("nothing keeps the wheel from reaching the page", () => {
  for (const name of names) assert.doesNotMatch(sheet(name), /overscroll-behavior/, name);
});

test("the open screen does not scroll by itself, and the role list has a height to scroll in", () => {
  const app = sheet("app.css");
  const rule = (selector) => app.match(new RegExp(`\\n${selector} \\{([^}]*)\\}`))?.[1] ?? "";
  assert.doesNotMatch(rule("main"), /overflow/);
  const feedRule = app.match(/\n\.rail,\n\.job-feed \{([^}]*)\}/)?.[1] ?? "";
  assert.match(feedRule, /position: sticky/);
  assert.match(feedRule, /overflow-y: auto/);
  assert.match(feedRule, /height: calc\(100dvh/);
});

test("the page loads every style file, each once", () => {
  const html = readFileSync(new URL("index.html", web), "utf8");
  const linked = [...html.matchAll(/href="\/styles\/([\w-]+\.css)"/g)].map((match) => match[1]);
  assert.deepEqual([...linked].sort(), [...names].sort());
  assert.ok(existsSync(new URL("styles/app.css", web)));
});

/** The colours of one theme, as [red, green, blue] from 0 to 1. */
function colours(theme) {
  const block = sheet("app.css").match(new RegExp(`\\[data-theme="${theme}"\\] \\{([^}]*)\\}`))[1];
  const found = {};
  for (const [, name, hex] of block.matchAll(/--([\w-]+): #([0-9a-f]{6});/g)) {
    found[name] = [0, 2, 4].map((at) => parseInt(hex.slice(at, at + 2), 16) / 255);
  }
  return found;
}
const light = (colour) => {
  const [r, g, b] = colour.map((part) => (part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contrast = (a, b) => {
  const [low, high] = [light(a), light(b)].sort((x, y) => x - y);
  return (high + 0.05) / (low + 0.05);
};

test("text can be read on every colour it stands on, in both themes", () => {
  const pairs = [
    ...["page", "surface", "sunken", "accent-soft"].flatMap((under) => [["text", under], ["muted", under]]),
    ["accent", "page"], ["accent", "surface"], ["accent", "accent-soft"], ["on-accent", "accent"], ["on-ink", "ink"],
    ...["good", "warn", "bad"].flatMap((tone) => [[tone, "surface"], [tone, `${tone}-soft`], ["text", `${tone}-soft`]]),
  ];
  for (const theme of ["light", "dark"]) {
    const found = colours(theme);
    for (const [over, under] of pairs) {
      const ratio = contrast(found[over], found[under]);
      assert.ok(ratio >= 4.5, `${theme}: ${over} on ${under} is ${ratio.toFixed(2)}`);
    }
  }
});

test("a hint in an empty field is as easy to read as other text", () => {
  const rule = sheet("app.css").match(/::placeholder\s*\{([^}]*)\}/)[1];
  assert.match(rule, /color: var\(--muted\)/);
  assert.match(rule, /opacity: 1;/); // Some browsers fade it by themselves.
});

test("what can be pressed or is selected is blue", () => {
  for (const theme of ["light", "dark"]) {
    for (const name of ["accent", "ink"]) {
      const [red, green, blue] = colours(theme)[name];
      assert.ok(blue > green && blue > red, `${theme}: --${name} is not blue`);
    }
  }
});
