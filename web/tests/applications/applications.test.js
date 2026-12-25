import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mountApplications } from "../../src/applications/applications.js";
import { createMarks } from "../../src/app/marks.js";
import { fakeApi, listing, refresh } from "../support/data.js";
import { all, button, click, fire, installDom, settle, text } from "../support/dom.js";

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
  assert.equal(changes, 1, "the mark on role 9, which has gone, was forgotten");
  changes = 0;
  assert.match(text(column("Saved")), /Data engineering intern/);
  assert.match(text(column("Applied")), /Web co-op/);
  assert.match(text(column("Offer")), /No offers tracked/);
  assert.match(text(root), /1 application on the go, 1 saved role/);
  const stage = all(column("Applied"), "select")[0];
  stage.value = "interviewing";
  await fire(stage, "change");
  assert.match(text(column("Interviewing")), /Web co-op/);
  assert.match(text(column("Applied")), /Nothing marked Applied/);
  assert.equal(changes, 1);
  assert.equal(marks.stageOf(9), null);
});

test("with nothing marked, the board says how to start", async () => {
  const { api } = fakeApi({ listings: { listings: [listing()], refresh: refresh() } });
  mountApplications(root, { api, marks: memoryMarks() });
  await settle();
  assert.match(text(root), /Nothing tracked yet/);
  assert.match(text(root), /Roles/);
});

test("stage filter shows one column and updates counts on the heading", async () => {
  const { api } = fakeApi({
    listings: {
      listings: [listing({ id: 2, title: "Web co-op" })],
      refresh: refresh(),
    },
  });
  const marks = memoryMarks({ "medici-stages": '{"2":"applied"}' });
  mountApplications(root, { api, marks });
  await settle();
  const stageFilter = all(root, (el) => el.tagName === "SELECT" && el.getAttribute("aria-label") === "Show stage")[0];
  stageFilter.value = "applied";
  await fire(stageFilter, "change");
  assert.equal(all(root, "section").length, 1);
  assert.match(text(root), /1 role/);
  assert.doesNotMatch(text(root), /Nothing marked Applied/);
});

test("remove from tracker clears saved and applied marks", async () => {
  const { api } = fakeApi({
    listings: { listings: [listing(), listing({ id: 2, title: "Web co-op" })], refresh: refresh() },
  });
  const marks = memoryMarks({ "medici-saved": "[1]", "medici-stages": '{"2":"applied"}' });
  mountApplications(root, { api, marks });
  await settle();
  const savedRemove = all(column("Saved"), (el) => el.tagName === "BUTTON" && text(el).includes("Remove"))[0];
  await fire(savedRemove, "click");
  assert.equal(marks.has("saved", 1), false);
  assert.equal(marks.stageOf(2), "applied");
  const removeApplied = all(column("Applied"), (el) => el.tagName === "BUTTON" && text(el).includes("Remove"))[0];
  await fire(removeApplied, "click");
  assert.equal(marks.stageOf(2), null);
});

test("last three days show a take-care signal beside the count", async () => {
  const { api } = fakeApi({
    listings: { listings: [listing({ days_left: 2 })], refresh: refresh() },
  });
  const marks = memoryMarks({ "medici-stages": '{"1":"applied"}' });
  mountApplications(root, { api, marks });
  await settle();
  assert.match(text(root), /Take care/);
  assert.match(text(root), /2 days left/);
});

const stageOf = (title) => all(root, (el) => el.getAttribute?.("aria-label") === `Stage for ${title}`)[0];

test("after a stage change the focus stays on that role, and the change is read out", async () => {
  const { api } = fakeApi({ listings: { listings: [listing({ id: 2, title: "Web co-op" })], refresh: refresh() } });
  const marks = memoryMarks({ "medici-stages": '{"2":"applied"}' });
  mountApplications(root, { api, marks });
  await settle();
  const status = all(root, (el) => el.getAttribute?.("role") === "status")[0];
  const select = stageOf("Web co-op");
  select.value = "offer";
  await fire(select, "change");
  assert.ok(document.activeElement === stageOf("Web co-op"));
  assert.equal(text(status), "Web co-op is now in Offer.");
});

test("a role that leaves the stage being shown hands the focus to the stage filter", async () => {
  const { api } = fakeApi({ listings: { listings: [listing({ id: 2, title: "Web co-op" })], refresh: refresh() } });
  mountApplications(root, { api, marks: memoryMarks({ "medici-stages": '{"2":"applied"}' }) });
  await settle();
  const filter = all(root, (el) => el.getAttribute?.("aria-label") === "Show stage")[0];
  filter.value = "applied";
  await fire(filter, "change");
  const select = stageOf("Web co-op");
  select.value = "offer";
  await fire(select, "change");
  assert.ok(document.activeElement === filter);
});
