import assert from "node:assert/strict";
import { test } from "node:test";

import { createMarks, liveCounts } from "../../src/app/marks.js";

function memoryStore(start = {}) {
  const data = { ...start };
  return {
    data,
    getItem: (key) => data[key] ?? null,
    setItem: (key, value) => {
      data[key] = value;
    },
  };
}

test("saved and applied marks toggle and are kept between visits", () => {
  const store = memoryStore();
  const marks = createMarks(store);
  assert.equal(marks.toggle("saved", 3), true);
  assert.equal(marks.toggle("applied", 3), true);
  assert.equal(marks.toggle("saved", 3), false);
  const again = createMarks(store);
  assert.equal(again.has("saved", 3), false);
  assert.equal(again.has("applied", 3), true);
});

test("marks on listings that have left Medici are forgotten", () => {
  const store = memoryStore({ "medici-saved": "[1,2,9]", "medici-stages": '{"9":"offer","2":"applied"}' });
  const marks = createMarks(store);
  marks.keepOnly([1, 2]);
  assert.deepEqual(JSON.parse(store.data["medici-saved"]), [1, 2]);
  assert.deepEqual(JSON.parse(store.data["medici-stages"]), { 2: "applied" });
});

test("only listing numbers are stored, and broken storage is ignored", () => {
  const store = memoryStore({
    "medici-saved": '["Wren Talbot-Ashe", 4, {"x":1}]',
    "medici-stages": '{"5":"hired","Wren":"applied"}',
  });
  const marks = createMarks(store);
  assert.equal(marks.count("saved"), 1);
  assert.equal(marks.count("applied"), 0);
  const blocked = createMarks({
    getItem: () => {
      throw new Error("blocked");
    },
    setItem: () => {
      throw new Error("blocked");
    },
  });
  assert.equal(blocked.toggle("saved", 1), true);
});

test("an application moves through stages, and old applied marks carry over", () => {
  const store = memoryStore({ "medici-applied": "[4]" });
  const marks = createMarks(store);
  assert.equal(marks.stageOf(4), "applied");
  marks.setStage(4, "interviewing");
  marks.setStage(6, "offer");
  assert.deepEqual(marks.byStage(), { applied: [], interviewing: [4], offer: [6], closed: [] });
  marks.setStage(6, null);
  assert.equal(marks.has("applied", 6), false);
  const again = createMarks(store);
  assert.equal(again.stageOf(4), "interviewing");
  assert.equal(again.count("applied"), 1);
});

test("the last visit is remembered for the next one", () => {
  const store = memoryStore();
  assert.equal(createMarks(store).lastVisit(), null);
  createMarks(store).visited(new Date("2026-12-20T10:00:00Z"));
  assert.equal(createMarks(store).lastVisit(), "2026-12-20T10:00:00.000Z");
});

test("home counts cover open listings only, and closed applications are not active", () => {
  const store = memoryStore({
    "medici-saved": "[1,2,9]",
    "medici-stages": '{"1":"applied","2":"interviewing","3":"offer","4":"closed","9":"applied"}',
  });
  const marks = createMarks(store);
  const open = [1, 2, 3, 4].map((id) => ({ id }));
  assert.deepEqual(liveCounts(open, marks), { saved: 2, active: 3 });
  assert.deepEqual(liveCounts([], marks), { saved: 0, active: 0 });
});

test("a role that is saved, has a stage, or both is on the board once", () => {
  const marks = createMarks(memoryStore());
  assert.equal(marks.onBoard(), 0);
  marks.toggle("saved", 1);
  marks.toggle("saved", 2);
  marks.setStage(2, "applied");
  marks.setStage(3, "closed");
  assert.equal(marks.onBoard(), 3);
});
