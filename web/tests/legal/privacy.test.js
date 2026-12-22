import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mountPrivacy } from "../../src/legal/privacy.js";
import { installDom, text } from "../support/dom.js";

let root;
let closed;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
  closed = false;
});

test("privacy notice mentions opt-out and local-only behaviour", () => {
  mountPrivacy(root, { onClose: () => {
    closed = true;
  } });
  assert.match(text(root), /Privacy notice/);
  assert.match(text(root), /never emails/);
  assert.match(text(root), /Opt-outs/);
});