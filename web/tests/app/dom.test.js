import assert from "node:assert/strict";
import { test } from "node:test";

import { h, link } from "../../src/app/dom.js";
import { installDom } from "../support/dom.js";

test("text stays text", () => {
  installDom();
  const el = h("p", {}, "<img src=x onerror=alert(1)>");
  assert.equal(el.childNodes.length, 1);
  assert.equal(el.textContent, "<img src=x onerror=alert(1)>");
});

test("only web addresses become outside links", () => {
  installDom();
  const good = link("https://a.example.test/x", "Original posting");
  assert.equal(good.tagName, "A");
  assert.equal(good.getAttribute("rel"), "noopener noreferrer");
  assert.equal(good.getAttribute("target"), "_blank");
  for (const bad of ["javascript:alert(1)", "data:text/html,x", " javascript:x", "//x", null, ""]) {
    assert.equal(link(bad, "Original posting"), null);
  }
});
