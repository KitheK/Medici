import assert from "node:assert/strict";
import { test } from "node:test";

import { createMarks } from "../../src/app/marks.js";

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
  const store = memoryStore({ "medici-saved": "[1,2,9]", "medici-applied": "[9]" });
  const marks = createMarks(store);
  marks.keepOnly([1, 2]);
  assert.deepEqual(JSON.parse(store.data["medici-saved"]), [1, 2]);
  assert.deepEqual(JSON.parse(store.data["medici-applied"]), []);
});

test("only listing numbers are stored, and broken storage is ignored", () => {
  const store = memoryStore({ "medici-saved": '["Ada Lovelace", 4, {"x":1}]', "medici-applied": "{" });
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
