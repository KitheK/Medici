import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mountApplications } from "../../src/applications/applications.js";
import { createMarks } from "../../src/app/marks.js";
import { fakeApi, listing, refresh } from "../support/data.js";
import { all, fire, installDom, settle, text } from "../support/dom.js";

let root;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
});

function memoryMarks(start = {}) {
  const data = { ...start };
  return createMarks({ getItem: (key) => data[key] ?? null, setItem: (key, value) => (data[key] = value) });
}

const column = (name) => all(root, (el) => el.tagName === "SECTION" && el.getAttribute("aria-label") === name)[0];

test("roles sit in the column of their stage, and move when the stage changes", async () => {
  const { api } = fakeApi({
    listings: {
      listings: [listing(), listing({ id: 2, title: "Web co-op" }), listing({ id: 3, title: "Data co-op" })],
      refresh: refresh(),
    },
  });
  const marks = memoryMarks({ "medici-saved": "[1]", "medici-stages": '{"2":"applied","9":"offer"}' });
  let changes = 0;
  mountApplications(root, { api, marks, onChange: () => (changes += 1) });
  await settle();
  assert.match(text(column("Saved")), /Data engineering intern/);
  assert.match(text(column("Applied")), /Web co-op/);
  assert.match(text(column("Offer")), /None/);
  assert.match(text(root), /1 application on the go, 1 saved role/);
  const stage = all(column("Applied"), "select")[0];
  stage.value = "interviewing";
  await fire(stage, "change");
  assert.match(text(column("Interviewing")), /Web co-op/);
  assert.match(text(column("Applied")), /None/);
  assert.equal(changes, 1);
  assert.equal(marks.stageOf(9), null);
});

test("with nothing marked, the board says how to start", async () => {
  const { api } = fakeApi({ listings: { listings: [listing()], refresh: refresh() } });
  mountApplications(root, { api, marks: memoryMarks() });
  await settle();
  assert.match(text(root), /Nothing applied to yet/);
});
