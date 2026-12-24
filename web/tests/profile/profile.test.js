import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mountProfile } from "../../src/profile/index.js";
import { h } from "../../src/app/dom.js";
import { all, installDom, text } from "../support/dom.js";

let root;
beforeEach(() => {
  root = installDom().createElement("div");
});
const tags = (name) => all(root, (el) => el.tagName === name);

const section = (key, title, { ready = true, unsaved = false } = {}) => ({
  key,
  title,
  ready,
  destroyed: 0,
  mount(element) {
    element.replaceChildren(h("h1", {}, title));
    return { unsaved: () => unsaved, destroy: () => (this.destroyed += 1) };
  },
});

test("with one section ready there is no menu", () => {
  mountProfile(root, { sections: [section("facts", "Your facts"), section("keys", "Keys", { ready: false })] });
  assert.equal(tags("NAV").length, 0);
  assert.match(text(root), /Your facts/);
});

test("the menu lists the ready sections and marks the open one", () => {
  mountProfile(root, { name: "keys", sections: [section("facts", "Your facts"), section("keys", "Keys")] });
  const links = tags("A");
  assert.deepEqual(links.map((a) => a.getAttribute("href")), ["#/profile/facts", "#/profile/keys"]);
  assert.deepEqual(links.map((a) => a.getAttribute("aria-current")), [null, "page"]);
  assert.equal(text(tags("H1")[0]), "Keys");
});

test("a section that is not ready, or not known, opens the first one", () => {
  for (const name of ["keys", "nothing"]) {
      mountProfile(root, { name, sections: [section("facts", "Your facts"), section("keys", "Keys", { ready: false })] });
      assert.equal(text(tags("H1")[0]), "Your facts");
  }
});

test("it passes on unsaved changes and closes its section", () => {
  const open = section("facts", "Your facts", { unsaved: true });
  const screen = mountProfile(root, { sections: [open] });
  assert.equal(screen.unsaved(), true);
  screen.destroy();
  assert.equal(open.destroyed, 1);
});
