import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mountSaved } from "../../src/saved/saved.js";
import { fakeApi, NOW, Problem, savedPerson } from "../support/data.js";
import { all, button, click, installDom, settle, text } from "../support/dom.js";

let root;
let files;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
  files = [];
});

const tobias = savedPerson({
  id: 6,
  name: "Tobias Wrenfield",
  role_text: "Platform engineer",
  excerpt: "Tobias Wrenfield keeps the platform running",
  stale_since: "2026-12-18T12:00:00+00:00",
});
const cards = () => all(root, "article");
async function mount(answers) {
  const fake = fakeApi(answers);
  const screen = mountSaved(root, {
    api: fake.api,
    now: () => NOW,
    download: (name, content) => files.push([name, content]),
  });
  await settle();
  return { ...fake, screen };
}

test("each person shows their source, exact excerpt and when their page was last checked", async () => {
  await mount({ saved: { saved: [savedPerson(), tobias] } });
  const [first, second] = cards().map(text);
  assert.match(first, /Marisol Fennimore/);
  assert.match(first, /Early talent recruiter at Brightloom Analytics/);
  assert.match(first, /Marisol Fennimore, Early talent recruiter/);
  assert.match(first, /Page last checked 2 days ago/);
  assert.match(first, /Deleted June 17, 2027 unless checked again/);
  assert.doesNotMatch(first, /no longer/);
  assert.match(second, /Page gone, or no longer names them, since 3 days ago/);
  const sources = all(cards()[0], "a").map((a) => a.getAttribute("href"));
  assert.deepEqual(sources, ["https://brightloom.example.test/team"]);
});

test("deleting one asks first, says it cannot be undone, then deletes only that person", async () => {
  const { calls } = await mount({
    saved: { saved: [savedPerson(), tobias] },
    deleteSaved: { deleted: 1 },
  });
  await click(root, "Delete Marisol Fennimore");
  assert.equal(calls.length, 1, "nothing is deleted before the answer");
  assert.match(text(cards()[0]), /cannot be undone/);
  await click(cards()[0], "Yes, delete");
  assert.deepEqual(calls[1], ["deleteSaved", 5]);
  assert.equal(cards().length, 1);
  assert.doesNotMatch(text(root), /Marisol/);
});

test("keeping someone changes nothing", async () => {
  const { calls } = await mount({ saved: { saved: [savedPerson()] } });
  await click(root, "Delete Marisol Fennimore");
  await click(root, "Keep");
  assert.equal(calls.length, 1);
  assert.ok(button(root, "Delete Marisol Fennimore"));
});

test("deleting everyone asks first, then leaves an empty list", async () => {
  const { calls } = await mount({
    saved: { saved: [savedPerson(), tobias] },
    deleteAllSaved: { deleted: 2 },
  });
  await click(root, "Delete all");
  assert.equal(calls.length, 1);
  assert.match(text(root), /Delete all 2 people\? This cannot be undone/);
  await click(root, "Yes, delete all");
  assert.deepEqual(calls[1], ["deleteAllSaved"]);
  assert.equal(cards().length, 0);
  assert.match(text(root), /Nobody saved yet/);
});

test("a failed delete says so and keeps the person", async () => {
  await mount({ saved: { saved: [savedPerson()] }, deleteSaved: new Problem("Medici is not running.") });
  await click(root, "Delete Marisol Fennimore");
  await click(root, "Yes, delete");
  assert.match(text(root), /Medici is not running/);
  assert.equal(cards().length, 1);
});

test("the export is downloaded as a file with exactly what the server holds", async () => {
  const data = { exported_at: "2026-12-21T15:00:00+00:00", contacts: [{ name: "Marisol Fennimore" }] };
  await mount({ saved: { saved: [savedPerson()] }, exportSaved: data });
  await click(root, "Export");
  assert.equal(files.length, 1);
  assert.equal(files[0][0], "medici-saved-people.json");
  assert.deepEqual(JSON.parse(files[0][1]), data);
});

test("with nobody saved there is nothing to export or delete, and the page says how to save", async () => {
  await mount({ saved: { saved: [] } });
  assert.match(text(root), /Nobody saved yet/);
  assert.deepEqual(all(root, "button"), []);
});

test("the page says deleting is not an opt-out, and how pages are checked again", async () => {
  await mount({ saved: { saved: [savedPerson()] } });
  assert.ok(button(root, "Opt out").getAttribute("href") === "#/opt-out");
  assert.match(text(root), /python -m medici\.network/);
});

test("a list that cannot be loaded says why", async () => {
  await mount({ saved: new Problem("Medici is not running.") });
  assert.match(text(root), /Medici is not running/);
});

test("server text is shown as text", async () => {
  await mount({ saved: { saved: [savedPerson({ name: "<b>Bold</b>" })] } });
  assert.match(text(root), /<b>Bold<\/b>/);
  assert.equal(all(root, "b").length, 0);
});

test("closing the screen gives back the memory of the exported file", async () => {
  let given = 0;
  const { api } = fakeApi({ saved: { saved: [tobias] }, exportSaved: { contacts: [] } });
  const screen = mountSaved(root, { api, now: () => NOW, download: () => () => (given += 1) });
  await settle();
  await click(root, "Export");
  assert.equal(given, 0);
  screen.destroy();
  assert.equal(given, 1);
});
