import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mountPrivacy } from "../../src/legal/privacy.js";
import { all, installDom, text } from "../support/dom.js";

let root;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
});

test("the notice states the real rules: 14 days, removal everywhere, nothing sent", () => {
  mountPrivacy(root);
  const words = text(root);
  assert.match(words, /deleted 14 days after Medici adds it/);
  assert.match(words, /removed from every listing/);
  assert.match(words, /never sends an email, a message or a connection request/);
  assert.doesNotMatch(words, /30 days|180 days/);
});

test("privacy sections pair icons with their headings", () => {
  mountPrivacy(root);
  assert.ok(all(root, "svg").length >= 5);
  assert.match(text(root), /What is kept, and for how long/);
  assert.match(text(root), /What Medici never does/);
});
