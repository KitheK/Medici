import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mountOptOut } from "../../src/legal/optout.js";
import { fakeApi, Problem } from "../support/data.js";
import { all, click, field, installDom, settle, text, type } from "../support/dom.js";

let root;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
});

const who = () => field(root, "Their email, profile link or name");
const company = () => field(root, "Company");

test("an opt-out by email is recorded, and the page does not repeat the address", async () => {
  const { api, calls } = fakeApi({ recordOptOut: { recorded: true } });
  mountOptOut(root, { api });
  await type(who(), "  morgan.vale@quillfeather.example.test ");
  await click(root, "Record the opt-out");
  assert.deepEqual(calls, [["recordOptOut", "morgan.vale@quillfeather.example.test", ""]]);
  assert.match(text(root), /Recorded\. Medici will not suggest this person again/);
  assert.doesNotMatch(text(root), /morgan\.vale/);
  assert.equal(who().value, "");
});

test("a name goes with its company", async () => {
  const { api, calls } = fakeApi({ recordOptOut: { recorded: true } });
  mountOptOut(root, { api });
  await type(who(), "Morgan Vale");
  await type(company(), "Quillfeather Labs");
  await click(root, "Record the opt-out");
  assert.deepEqual(calls, [["recordOptOut", "Morgan Vale", "Quillfeather Labs"]]);
});

test("nothing is sent while the first field is empty", async () => {
  const { api, calls } = fakeApi({});
  mountOptOut(root, { api });
  await click(root, "Record the opt-out");
  assert.deepEqual(calls, []);
  assert.match(text(root), /Enter their email, profile link or name/);
});

test("the server's reason is shown on the field it concerns", async () => {
  const message = "A name needs the company too. An email or profile link works alone.";
  const { api } = fakeApi({
    recordOptOut: new Problem("Check the highlighted field.", { fields: { company: message } }),
  });
  mountOptOut(root, { api });
  await type(who(), "Morgan Vale");
  await click(root, "Record the opt-out");
  await settle();
  assert.equal(company().getAttribute("aria-invalid"), "true");
  assert.match(text(root), /A name needs the company too/);
  assert.doesNotMatch(text(root), /Recorded\./);
  assert.equal(who().value, "Morgan Vale");
});

test("the page explains the rules and offers no way to send anything", () => {
  const { api } = fakeApi({});
  mountOptOut(root, { api });
  const words = text(root);
  assert.match(words, /Draft — awaiting legal review \(E0-2\)/);
  assert.match(words, /keyed hash/);
  assert.match(words, /removed from every listing/);
  const buttons = all(root, "button").map(text);
  assert.deepEqual(buttons, ["Record the opt-out"]);
  const links = all(root, (el) => el.tagName === "A").map((a) => a.getAttribute("href"));
  assert.ok(links.includes("#/privacy"));
});
