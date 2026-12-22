// Rules that hold for every file of the web app.
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

const root = fileURLToPath(new URL("../../", import.meta.url));
const files = [
  "index.html",
  ...["src", "styles"].flatMap((dir) =>
    readdirSync(join(root, dir), { recursive: true })
      .filter((name) => /\.(js|css|html)$/.test(name))
      .map((name) => join(dir, name)),
  ),
].map((name) => ({ name, text: readFileSync(join(root, name), "utf8") }));

test("server text can never become HTML", () => {
  for (const { name, text } of files) {
    assert.doesNotMatch(
      text,
      /innerHTML|outerHTML|insertAdjacentHTML|document\.write|DOMParser|\beval\(|createContextualFragment/,
      name,
    );
  }
});

test("nothing can send: no mail links and no send button", () => {
  for (const { name, text } of files) {
    assert.doesNotMatch(text, /mailto:|sms:|sendBeacon/i, name);
    assert.doesNotMatch(text, /["'`>]\s*(send|connect|message)\b/i, name);
  }
});

test("only api.js talks to the server, and nothing is loaded from elsewhere", () => {
  for (const { name, text } of files) {
    if (!name.endsWith("api.js")) assert.doesNotMatch(text, /\bfetch\(|XMLHttpRequest/, name);
    assert.doesNotMatch(text, /(src|href|from|import|url\()\s*[=(]?\s*["']?https?:/, name);
  }
});

test("the page has no inline script or style, which the server's policy blocks", () => {
  const html = files[0].text;
  assert.doesNotMatch(html, /<style|\sstyle=|\son\w+=/);
  assert.doesNotMatch(html, /<script(?![^>]*\ssrc=)/);
});
