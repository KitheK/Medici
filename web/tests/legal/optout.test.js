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

const name = () => field(root, "Their name");
const company = () => field(root, "Company");
const email = () => field(root, "Their email");
const ok = { recordOptOut: { recorded: true } };

test("an opt-out is recorded by name and company, and the page does not repeat them", async () => {
  const { api, calls } = fakeApi(ok);
  mountOptOut(root, { api });
  await type(name(), "  Morgan Vale ");
  await type(company(), "Quillfeather Labs");
  await type(email(), "morgan.vale@quillfeather.example.test");
  await click(root, "Record the opt-out");
  assert.deepEqual(calls, [
    [
      "recordOptOut",
      { name: "Morgan Vale", company: "Quillfeather Labs", email: "morgan.vale@quillfeather.example.test" },
    ],
  ]);
  assert.match(text(root), /Recorded\. Medici will not suggest this person again/);
  assert.doesNotMatch(text(root), /Morgan|Quillfeather|morgan\.vale/);
  assert.equal(name().value, "");
  assert.equal(email().value, "");
});

test("the email is optional", async () => {
  const { api, calls } = fakeApi(ok);
  mountOptOut(root, { api });
  await type(name(), "Morgan Vale");
  await type(company(), "Quillfeather Labs");
  await click(root, "Record the opt-out");
  assert.deepEqual(calls, [["recordOptOut", { name: "Morgan Vale", company: "Quillfeather Labs", email: "" }]]);
});

test("nothing is sent without both a name and a company", async () => {
  const { api, calls } = fakeApi({});
  mountOptOut(root, { api });
  await type(email(), "morgan.vale@quillfeather.example.test");
  await click(root, "Record the opt-out");
  assert.deepEqual(calls, []);
  assert.equal(name().getAttribute("aria-invalid"), "true");
  assert.equal(company().getAttribute("aria-invalid"), "true");
  assert.match(text(root), /Enter their name/);
  assert.match(text(root), /Enter the company/);
});

test("the server's reason is shown on the field it concerns", async () => {
  const message = "Enter an email address, or leave this empty.";
  const { api } = fakeApi({
    recordOptOut: new Problem(message, { fields: { email: message } }),
  });
  mountOptOut(root, { api });
  await type(name(), "Morgan Vale");
  await type(company(), "Quillfeather Labs");
  await type(email(), "https://profiles.example.test/m");
  await click(root, "Record the opt-out");
  await settle();
  assert.equal(email().getAttribute("aria-invalid"), "true");
  assert.equal(text(root).split(message).length, 2, "the reason is shown once");
  assert.doesNotMatch(text(root), /Recorded\./);
  assert.equal(name().value, "Morgan Vale");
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
