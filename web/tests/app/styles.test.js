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
