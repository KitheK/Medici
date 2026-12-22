import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { createMarks } from "../../src/app/marks.js";
import { mountListings } from "../../src/listings/listings.js";
import { mountPaste } from "../../src/listings/paste.js";
import { fakeApi, listing, NOW, Problem, refresh } from "../support/data.js";
import { all, button, click, field, fire, installDom, settle, text, type } from "../support/dom.js";

let root;
let listingsHandle = null;
beforeEach(() => {
  listingsHandle?.destroy?.();
  listingsHandle = null;
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
});
const poll = async () => {};
const mount = (api, extra = {}) => {
  listingsHandle?.destroy?.();
  listingsHandle = mountListings(root, { api, filters: {}, now: () => NOW, poll, ...extra });
  return listingsHandle;
};
const rows = () => all(root, "li").map((row) => text(row));

test("each row links to its page and the original, and says when it goes", async () => {
  const { api } = fakeApi({
    listings: { listings: [listing({ contact_count: 3 })], refresh: refresh() },
  });
  mount(api);
  assert.match(text(root), /Loading/);
  await settle();
  assert.equal(button(root, "Data engineering intern").getAttribute("href"), "#/listing/1");
  assert.equal(
    button(root, "Original posting for Data engineering intern").getAttribute("href"),
    "https://jobs.example.test/brightloom/1",
  );
  assert.match(rows()[0], /Brightloom Analytics/);
  assert.match(rows()[0], /13 days left/);
  assert.match(rows()[0], /3 contacts/);
  assert.match(text(root), /1 open role/);
});

test("searching and filtering narrow the list, and can be cleared", async () => {
  const { api } = fakeApi({
    listings: {
      listings: [
        listing(),
        listing({ id: 2, title: "Web co-op", source: "canadian", contact_count: 1 }),
      ],
      refresh: refresh(),
    },
  });
  const filters = {};
  mount(api, { filters });
  await settle();
  await type(field(root, "Search"), "web");
  assert.equal(rows().length, 1);
  assert.equal(filters.query, "web");
  const source = field(root, "Source");
  source.value = "simplify";
  await fire(source, "change");
  assert.equal(rows().length, 0);
  assert.match(text(root), /No roles match these filters/);
  assert.match(text(root), /Active filters:/);
  await click(root, "Clear search and filters");
  assert.equal(rows().length, 2);
  const found = field(root, "Found contacts");
  found.checked = true;
  await fire(found, "change");
  assert.equal(rows().length, 1);
});

test("an empty list says what to do", async () => {
  const { api } = fakeApi({
    listings: { listings: [], refresh: refresh({ last_run_at: null }) },
  });
  mount(api);
  await settle();
  assert.match(text(root), /No roles yet/);
  assert.match(text(root), /Never refreshed/);
  button(root, "Refresh now");
  button(root, "Paste a job");
});

test("a failed load says so and can be tried again", async () => {
  let up = false;
  const { api } = fakeApi({
    listings: () => {
      if (!up) throw new Problem("Medici is not running.");
      return { listings: [listing()], refresh: refresh() };
    },
  });
  mount(api);
  await settle();
  assert.match(text(root), /Medici is not running/);
  up = true;
  await click(root, "Try again");
  assert.equal(rows().length, 1);
});

test("refresh now shows progress, then the new roles and any source that failed", async () => {
  let done = false;
  const { api, calls } = fakeApi({
    listings: () => ({
      listings: done ? [listing(), listing({ id: 2 })] : [listing()],
      refresh: refresh(done ? { added: 1, failed: ["boards"] } : {}),
    }),
    refresh: { refresh: refresh({ running: true }) },
    refreshState: () => {
      const state = refresh(done ? { added: 1, failed: ["boards"] } : { running: true });
      done = true;
      return { refresh: state };
    },
  });
  mount(api);
  await settle();
  await click(root, "Refresh now");
  await settle();
  assert.equal(calls.filter(([name]) => name === "refresh").length, 1);
  assert.equal(rows().length, 2);
  assert.match(text(root), /1 new role/);
  assert.match(text(root), /Could not read: job boards/);
});

test("a refresh that is not available says so", async () => {
  const { api } = fakeApi({
    listings: { listings: [listing()], refresh: refresh() },
    refresh: new Problem("Refreshing is not available yet."),
  });
  mount(api);
  await settle();
  await click(root, "Refresh now");
  assert.match(text(root), /Refreshing is not available yet/);
  assert.equal(button(root, "Refresh now").disabled, false);
});

test("a job can be pasted in", async () => {
  const visited = [];
  const { api, calls } = fakeApi({ addListing: { listing: listing({ id: 9 }), duplicate: false } });
  mountPaste(root, { api, go: (hash) => visited.push(hash) });
  await type(field(root, "Link to the posting"), "https://jobs.example.test/9");
  await type(field(root, "Company"), "Larkspur Robotics");
  await type(field(root, "Job title"), "Developer");
  await type(field(root, "Place"), "Guelph, ON");
  await type(field(root, "Job text"), "We build robots.");
  await click(root, "Add this job");
  assert.deepEqual(calls[0][1], {
    url: "https://jobs.example.test/9",
    company: "Larkspur Robotics",
    title: "Developer",
    locations: ["Guelph, ON"],
    text: "We build robots.",
  });
  assert.deepEqual(visited, ["#/listing/9"]);
});

test("a refused job keeps the text and marks what is missing", async () => {
  const { api } = fakeApi({
    addListing: new Problem("A few details are missing.", { fields: { url: "Enter the link" } }),
  });
  mountPaste(root, { api, go: () => assert.fail("must stay") });
  await type(field(root, "Company"), "Larkspur Robotics");
  await click(root, "Add this job");
  assert.match(text(root), /Enter the link/);
  assert.equal(field(root, "Link to the posting").getAttribute("aria-invalid"), "true");
  assert.equal(field(root, "Company").value, "Larkspur Robotics");
});

function memoryMarks(start = {}) {
  const data = { ...start };
  return createMarks({ getItem: (key) => data[key] ?? null, setItem: (key, value) => (data[key] = value) });
}

test("roles can be saved, shown on their own, and forgotten when they leave", async () => {
  const { api } = fakeApi({
    listings: {
      listings: [listing(), listing({ id: 2, title: "Web co-op" })],
      refresh: refresh(),
    },
  });
  const marks = memoryMarks({ "medici-saved": "[7]" });
  mount(api, { marks });
  await settle();
  assert.equal(marks.has("saved", 7), false);
  await click(root, "Save Web co-op");
  await settle();
  assert.equal(button(root, "Saved — Web co-op").getAttribute("aria-pressed"), "true");
  await click(root, "Saved (1)");
  assert.equal(rows().length, 1);
  assert.match(rows()[0], /Web co-op/);
  await click(root, "All (2)");
  assert.equal(rows().length, 2);
});

test("saved-only view with nothing saved suggests browsing all roles", async () => {
  const { api } = fakeApi({
    listings: { listings: [listing()], refresh: refresh() },
  });
  mount(api, { marks: memoryMarks() });
  await settle();
  await click(root, "Saved (0)");
  assert.match(text(root), /No saved roles yet/);
  await click(root, "Browse all roles");
  assert.equal(rows().length, 1);
});

test("clear filters from the summary drops active filters", async () => {
  const { api } = fakeApi({
    listings: { listings: [listing(), listing({ id: 2 })], refresh: refresh() },
  });
  const filters = { query: "missing" };
  mount(api, { filters });
  await settle();
  assert.match(text(root), /Active filters:/);
  await click(root, "Clear filters");
  assert.equal(rows().length, 2);
});

test("the open role is marked in the list, with its applied mark", async () => {
  const { api } = fakeApi({
    listings: { listings: [listing(), listing({ id: 2, title: "Web co-op" })], refresh: refresh() },
  });
  const marks = memoryMarks({ "medici-applied": "[2]" });
  const list = mount(api, { marks });
  await settle();
  list.select(2);
  assert.equal(button(root, "Web co-op").getAttribute("aria-current"), "page");
  assert.equal(button(root, "Data engineering intern").getAttribute("aria-current"), null);
  assert.match(rows().find((row) => row.includes("Web co-op")), /Applied/);
  assert.doesNotMatch(rows().find((row) => row.includes("Data engineering")), /Applied/);
});
