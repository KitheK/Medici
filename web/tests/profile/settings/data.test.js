import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mount } from "../../../src/profile/data.js";
import { fakeApi, Problem } from "../../support/data.js";
import { all, button, click, field, fire, installDom, settle, text, type } from "../../support/dom.js";

const COUNTS = { facts: 12, drafts: 3, saved_people: 1, keys: 2, opt_outs: 4 };

function storage(start = {}) {
  const held = new Map(Object.entries(start));
  return {
    held,
    get length() {
      return held.size;
    },
    key: (index) => [...held.keys()][index] ?? null,
    getItem: (name) => held.get(name) ?? null,
    setItem: (name, value) => held.set(name, value),
    removeItem: (name) => held.delete(name),
  };
}

let root;
let local;
let session;
let files;
let reloads;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
  local = storage({
    "medici-saved": "[1,2]",
    "medici-stages": "{}",
    "medici-theme": "dark",
    "medici-last-visit": '"x"',
    other: "kept",
  });
  session = storage();
  files = [];
  reloads = 0;
});

async function open(answers = {}) {
  const fake = fakeApi({ dataSummary: COUNTS, ...answers });
  const screen = mount(root, {
    api: fake.api,
    local: () => local,
    session: () => session,
    download: (...args) => files.push(args),
    reload: () => (reloads += 1),
  });
  await settle();
  return { ...fake, screen };
}

test("it lists what is stored and how long each stays", async () => {
  await open();
  const rows = all(root, "li").map(text);
  const row = (words) => rows.find((line) => line.includes(words));
  assert.match(row("12 facts"), /until you delete your facts/);
  assert.match(row("3 drafts"), /14 days/);
  assert.match(row("1 saved person"), /180 days/);
  assert.match(row("2 saved roles"), /this browser/);
  assert.match(row("2 keys"), /until removed/);
  assert.match(row("4 opt-outs"), /Kept, even/);
});

test("the download warns first that it holds other people's details", async () => {
  const { calls } = await open({ exportData: { facts: { tools: ["Python"] } } });
  assert.match(text(root), /other people's details/);
  assert.match(text(root), /never holds a key/);
  assert.deepEqual(calls, [["dataSummary"]]);
  await click(root, "Download my data");
  assert.equal(files.length, 1);
  assert.match(files[0][0], /^medici-.*\.json$/);
  assert.deepEqual(JSON.parse(files[0][1]), { facts: { tools: ["Python"] } });
  assert.match(text(root), /keep it somewhere private/);
});

test("it says that deleting facts keeps preferences", async () => {
  await open();
  assert.match(text(root), /Your preferences, drafts, saved people and keys stay/);
});

test("privacy: it says that people found for open roles are not part of everything", async () => {
  await open();
  assert.match(text(root), /Open roles stay, with the people found for them/);
});

test("a key set in the terminal is said not to be counted, or deleted here", async () => {
  await open();
  assert.match(text(root), /set in the terminal is not counted/);
  assert.match(text(root), /set in the terminal is not Medici's to delete/);
});

test("when only part could be deleted it says what is left and counts again", async () => {
  const left = new Problem("Medici could not delete the Anthropic key.", { code: "partly_deleted" });
  const { calls } = await open({ deleteData: left });
  await type(field(root, "Type DELETE"), "DELETE");
  await click(root, "Delete everything");
  assert.match(text(root), /could not delete the Anthropic key\. The marks in this browser are still here/);
  assert.deepEqual(calls.at(-1), ["dataSummary"]);
  assert.equal(local.held.size, 5);
  assert.equal(reloads, 0);
});

test("deleting facts asks first and leaves this browser's marks", async () => {
  const { calls } = await open({ deleteData: { deleted: true } });
  await click(root, "Delete my facts");
  assert.equal(calls.length, 1);
  await click(root, "Yes, delete my facts");
  assert.deepEqual(calls[1], ["deleteData", "facts"]);
  assert.deepEqual(calls[2], ["dataSummary"]);
  assert.match(text(root), /Your facts were deleted/);
  assert.equal(local.held.size, 5);
});

test("privacy: delete everything needs DELETE typed exactly", async () => {
  const { calls } = await open({ deleteData: { deleted: true } });
  for (const typed of ["", "delete", "DELETE all"]) {
    await type(field(root, "Type DELETE"), typed);
    await click(root, "Delete everything");
    assert.equal(field(root, "Type DELETE").getAttribute("aria-invalid"), "true");
  }
  assert.deepEqual(calls, [["dataSummary"]]);
  await type(field(root, "Type DELETE"), " DELETE ");
  await click(root, "Delete everything");
  assert.deepEqual(calls.at(-1), ["deleteData", "everything"]);
});

test("privacy: it clears this browser's marks and starts again, and says it is done", async () => {
  await open({ deleteData: { deleted: true } });
  await type(field(root, "Type DELETE"), "DELETE");
  await click(root, "Delete everything");
  assert.deepEqual([...local.held.keys()], ["other"]);
  assert.equal(reloads, 1);

  await open();
  assert.match(text(root), /Everything was deleted/);
  await open();
  assert.doesNotMatch(text(root), /Everything was deleted/, "said once");
});

test("privacy: the page says that opt-outs stay, and why", async () => {
  await open();
  const words = text(root);
  assert.match(words, /Opt-outs and their key stay/);
  assert.match(words, /forget who asked to be left out/);
});

test("a failed delete says so and clears nothing here", async () => {
  await open({ deleteData: new Problem("Medici is not running.") });
  await type(field(root, "Type DELETE"), "DELETE");
  await click(root, "Delete everything");
  assert.match(text(root), /Medici is not running/);
  assert.equal(local.held.size, 5);
  assert.equal(reloads, 0);
});

test("blocked storage does not stop a delete", async () => {
  local = new Proxy({}, { get: () => { throw new Error("blocked"); } });
  session = local;
  const { calls } = await open({ deleteData: { deleted: true } });
  await type(field(root, "Type DELETE"), "DELETE");
  await click(root, "Delete everything");
  assert.deepEqual(calls.at(-1), ["deleteData", "everything"]);
  assert.equal(reloads, 1);
});

test("counts that cannot be loaded can be asked for again", async () => {
  await open({ dataSummary: new Problem("Your data is not available yet.") });
  assert.match(text(root), /not available yet/);
  await fire(button(root, "Try again"), "click");
});
