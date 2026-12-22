import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { h } from "../../src/app/dom.js";
import { icon, ICONS } from "../../src/app/icons.js";
import { installDom, text } from "../support/dom.js";

beforeEach(() => installDom());

test("icons are drawn in the SVG namespace, hidden from screen readers, and add no words", () => {
  for (const name of ICONS) {
    const drawn = icon(name);
    assert.equal(drawn.namespace, "http://www.w3.org/2000/svg", name);
    assert.equal(drawn.getAttribute("aria-hidden"), "true", name);
    assert.ok(drawn.childNodes.length > 0, name);
  }
  assert.equal(text(h("button", {}, icon("copy"), "Copy")), "Copy");
});

test("an unknown icon is a mistake, not a blank", () => {
  assert.throws(() => icon("rocket"), /no icon named rocket/);
});
