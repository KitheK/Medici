import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { h } from "../../src/app/dom.js";
import { icon, ICONS } from "../../src/app/icons.js";
import { installDom, text } from "../support/dom.js";

beforeEach(() => installDom());

const FORBIDDEN = new Set(["send", "connect", "message"]);

test("icons are drawn in the SVG namespace, hidden from screen readers, and add no words", () => {
  for (const name of ICONS) {
    const drawn = icon(name);
    assert.equal(drawn.namespace, "http://www.w3.org/2000/svg", name);
    assert.equal(drawn.getAttribute("aria-hidden"), "true", name);
    assert.equal(drawn.getAttribute("stroke-linecap"), "round", name);
    assert.equal(drawn.getAttribute("stroke-linejoin"), "round", name);
    assert.equal(drawn.getAttribute("stroke-width"), "1.75", name);
    assert.ok(drawn.childNodes.length > 0, name);
    const svgTags = new Set(["path", "circle", "rect", "line", "polyline", "g"]);
    for (const child of drawn.childNodes) {
      assert.ok(svgTags.has(child.tagName.toLowerCase()), `${name}:${child.tagName}`);
    }
  }
  assert.equal(text(h("button", {}, icon("copy"), "Copy")), "Copy");
});

test("icon names stay clear of forbidden send wording", () => {
  for (const name of ICONS) {
    assert.equal(FORBIDDEN.has(name), false, name);
    assert.doesNotMatch(name, /^(send|connect|message)$/i);
  }
});

test("product icon set covers navigation, workflow, and empty states", () => {
  const required = [
    "roles",
    "board",
    "facts",
    "privacy",
    "search",
    "filters",
    "sort",
    "clear",
    "plus",
    "refresh",
    "star",
    "saved",
    "ending",
    "applied",
    "interviewing",
    "offer",
    "closed",
    "copied",
    "caution",
    "verified",
    "shield",
    "building",
    "inbox",
    "draft",
    "edit",
    "skills",
    "match",
    "sun",
    "moon",
    "back",
    "chevron",
    "arrow",
  ];
  for (const name of required) assert.ok(ICONS.includes(name), name);
});

test("an unknown icon is a mistake, not a blank", () => {
  assert.throws(() => icon("rocket"), /no icon named rocket/);
});