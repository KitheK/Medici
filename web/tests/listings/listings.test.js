import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { createMarks } from "../../src/app/marks.js";
import { mountListings, spotlightListingCard } from "../../src/listings/listings.js";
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

test("each row links to its page, and says when it goes", async () => {
  const { api } = fakeApi({
    listings: { listings: [listing({ contact_count: 3 })], refresh: refresh() },
  });
  mount(api);
  assert.match(text(root), /Loading/);
  await settle();
  assert.equal(button(root, "Data engineering intern").getAttribute("href"), "#/listing/1");
  assert.match(rows()[0], /Toronto, ON/);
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
  const panel = all(root, (el) => el.className === "empty")[0];
  assert.equal(button(panel, "Paste a job").getAttribute("href"), "#/add");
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
  // One offer, in the empty panel itself.
  const panel = all(root, (el) => el.className === "empty")[0];
  assert.equal(button(panel, "Paste a job").getAttribute("href"), "#/add");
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

// 300 roles, newest first by number: role 1 is the newest.
const HOUR = 60 * 60 * 1000;
const many = (count = 300) =>
  Array.from({ length: count }, (_, index) =>
    listing({
      id: index + 1,
      title: `Role ${index + 1}`,
      company: index === 249 ? "Larkspur Robotics" : "Brightloom Analytics",
      posted_at: new Date(NOW - (index + 1) * HOUR).toISOString(),
      days_left: index === 299 ? 1 : 13,
    }),
  );
const mountMany = async (extra = {}, count = 300) => {
  const { api } = fakeApi({ listings: { listings: many(count), refresh: refresh() } });
  const handle = mount(api, extra);
  await settle();
  return handle;
};
// Compared by hand: printing two page elements when they differ takes more memory than a test has.
const focusIs = (el) => assert.ok(document.activeElement === el, `focus is on "${text(document.activeElement)}"`);
const counted = () => text(all(root, (el) => el.className.includes("count"))[0]);

test("300 roles draw 15 rows, and Show more adds 15 and moves to the first new one", async () => {
  await mountMany();
  assert.equal(rows().length, 15);
  assert.equal(counted(), "Showing 15 of 300, newest first");
  const before = all(root, "li");
  await click(root, "Show 15 more");
  assert.equal(rows().length, 30);
  assert.equal(counted(), "Showing 30 of 300, newest first");
  focusIs(button(root, "Role 16"));
  assert.ok(all(root, "li").slice(0, 15).every((row, index) => row === before[index]));
});

test("the last Show more adds what is left, then goes away", async () => {
  await mountMany({}, 18);
  await click(root, "Show 3 more");
  assert.equal(rows().length, 18);
  assert.equal(counted(), "Showing 18 of 18, newest first");
  assert.throws(() => button(root, "Show 3 more"));
  focusIs(button(root, "Role 16"));
});

test("search, filters and order cover every role and go back to the first 15", async () => {
  await mountMany();
  await click(root, "Show 15 more");
  await type(field(root, "Search"), "larkspur");
  assert.equal(rows().length, 1);
  assert.match(rows()[0], /Role 250/);
  assert.equal(counted(), "Showing 1 of 1 matching role, newest first");
  await type(field(root, "Search"), "");
  assert.equal(rows().length, 15);
  await click(root, "Show 15 more");
  const order = field(root, "Order");
  order.value = "ending";
  await fire(order, "change");
  assert.equal(rows().length, 15);
  assert.match(rows()[0], /Role 300/);
  await click(root, "Show 15 more");
  const place = field(root, "Place");
  place.value = "Ontario";
  await fire(place, "change");
  assert.equal(rows().length, 15);
});

test("opening a role further down shows the list as far as that role", async () => {
  const list = await mountMany();
  const before = all(root, "li");
  list.select(40);
  assert.equal(rows().length, 40);
  assert.equal(button(root, "Role 40").getAttribute("aria-current"), "page");
  assert.ok(all(root, "li").slice(0, 15).every((row, index) => row === before[index]));
  list.select(3);
  assert.equal(rows().length, 40, "opening a role higher up takes nothing away");
  assert.equal(button(root, "Role 40").getAttribute("aria-current"), null);
});

test("a role opened before the list has loaded is reached too", async () => {
  await mountMany({ selected: 22 });
  assert.equal(rows().length, 22);
  assert.equal(button(root, "Role 22").getAttribute("aria-current"), "page");
});

test("saving a role keeps its row and the focus", async () => {
  await mountMany({ marks: memoryMarks() });
  const save = button(root, "Save Role 2");
  save.focus();
  await fire(save, "click");
  assert.ok(button(root, "Saved — Role 2") === save);
  assert.equal(save.getAttribute("aria-pressed"), "true");
  assert.equal(save.isConnected, true);
  focusIs(save);
});

test("taking a role off the saved list moves focus to the next one, then to the way back", async () => {
  await mountMany({ marks: memoryMarks({ "medici-saved": "[2,3]" }) });
  await click(root, "Saved (2)");
  assert.equal(counted(), "Showing 2 of 2 saved roles, newest first");
  await click(root, "Saved — Role 2");
  focusIs(button(root, "Saved — Role 3"));
  await click(root, "Saved — Role 3");
  focusIs(button(root, "Browse all roles"));
});

test("a refresh keeps the rows already shown", async () => {
  let count = 300;
  const { api } = fakeApi({
    listings: () => ({ listings: many(count), refresh: refresh() }),
    refresh: { refresh: refresh({ running: true }) },
    refreshState: () => {
      count = 301;
      return { refresh: refresh() };
    },
  });
  mount(api);
  await settle();
  await click(root, "Show 15 more");
  await click(root, "Refresh now");
  await settle();
  assert.equal(rows().length, 30);
  assert.equal(counted(), "Showing 30 of 301, newest first");
});

test("a role in many places names two and counts the rest", async () => {
  const locations = ["Toronto, ON", "Ottawa, ON", "Calgary, AB", "Halifax, NS"];
  const { api } = fakeApi({
    listings: { listings: [listing({ locations })], refresh: refresh() },
  });
  mount(api);
  await settle();
  assert.match(rows()[0], /Toronto, ON · Ottawa, ON and 2 more/);
});

const PREFERENCES = { places: ["Toronto"], remote: "any", show_words: [], hide_words: ["senior"] };
const mixed = {
  listings: {
    listings: [
      listing(),
      listing({ id: 2, title: "Senior data engineer" }),
      listing({ id: 3, title: "Web co-op", locations: ["Halifax, NS"] }),
    ],
    refresh: refresh(),
  },
};

test("my preferences narrow the list, say how many they leave out, and one click shows all", async () => {
  const { api } = fakeApi({ ...mixed, profile: { preferences: PREFERENCES } });
  const filters = {};
  mount(api, { filters });
  await settle();
  assert.equal(button(root, "Use my preferences").getAttribute("aria-pressed"), "false");
  await click(root, "Use my preferences");
  assert.equal(rows().length, 1);
  assert.equal(button(root, "Use my preferences").getAttribute("aria-pressed"), "true");
  assert.match(text(root), /leave out 2 of 3 roles: Toronto; or remote, no titles with senior\./);
  assert.match(text(root), /Showing 1 of 1 matching role/);
  await type(field(root, "Search"), "engineering");
  assert.match(text(root), /leave out 2 of 3 roles.*Other filters: search “engineering”/);
  await click(root, "Show all roles");
  assert.equal(rows().length, 3);
  assert.equal(filters.preferences, null);
  await click(root, "Use my preferences");
  await click(root, "Use my preferences");
  assert.equal(rows().length, 3, "pressing it again turns it off");
});

test("preferences that leave nothing out say so and lead to where they are set", async () => {
  const { api } = fakeApi({
    ...mixed,
    profile: { preferences: { places: [], remote: "any", show_words: [], hide_words: [] } },
  });
  mount(api);
  await settle();
  await click(root, "Use my preferences");
  assert.equal(rows().length, 3);
  assert.equal(button(root, "Say what you look for").getAttribute("href"), "#/profile/preferences");
});

test("a list that uses the preferences follows a change to them, and others do not", async () => {
  const { api } = fakeApi({ ...mixed, profile: { preferences: PREFERENCES } });
  const list = mount(api);
  await settle();
  list.preferencesSaved({ ...PREFERENCES, places: ["Halifax"] });
  assert.equal(rows().length, 3);
  await click(root, "Use my preferences");
  list.preferencesSaved({ ...PREFERENCES, places: ["Halifax"] });
  assert.deepEqual(rows().map((row) => /Web co-op/.test(row)), [true]);
});

test("a profile that cannot be read leaves the list as it is", async () => {
  const { api } = fakeApi({ ...mixed, profile: new Problem("Medici is not running.") });
  mount(api);
  await settle();
  await click(root, "Use my preferences");
  assert.equal(rows().length, 3);
  assert.match(text(root), /not running/);
});

test("the focus can go back to the role that was open", async () => {
  const { api } = fakeApi(mixed);
  const list = mount(api);
  await settle();
  assert.equal(list.focusRole(3), true);
  assert.equal(document.activeElement, button(root, "Web co-op"));
  assert.equal(list.focusRole(99), false);
});

test("the number of contacts on a row can change without loading the list again", async () => {
  const { api } = fakeApi({ listings: { listings: [listing()], refresh: refresh() } });
  const handle = mount(api);
  await settle();
  assert.doesNotMatch(rows()[0], /contact/);
  const link = button(root, "Data engineering intern");
  handle.setContacts(1, 2);
  assert.match(rows()[0], /2 contacts/);
  assert.ok(button(root, "Data engineering intern") === link, "the row stays, with its focus");
  handle.setContacts(1, 0);
  assert.doesNotMatch(rows()[0], /contact/);
});

test("the page hears when the marks of roles that have gone are forgotten", async () => {
  const { api } = fakeApi({ listings: { listings: [listing()], refresh: refresh() } });
  const marks = createMarks(null);
  marks.toggle("saved", 1);
  marks.toggle("saved", 99);
  const heard = [];
  mount(api, { marks, onForgotten: () => heard.push(marks.onBoard()) });
  await settle();
  assert.deepEqual(heard, [1]);
});

test("a job that was added opens without a question; a half-filled form still asks", async () => {
  const { api } = fakeApi({ addListing: { listing: listing({ id: 7 }) } });
  const asked = [];
  const screen = mountPaste(root, { api, go: (hash) => asked.push([hash, screen.unsaved()]) });
  type(field(root, "Company"), "Oakmoss Labs");
  assert.equal(screen.unsaved(), true);
  await click(root, "Add this job");
  assert.deepEqual(asked, [["#/listing/7", false]]);
});

test("a job that could not be added keeps the form, which still asks", async () => {
  const { api } = fakeApi({ addListing: new Problem("Enter a link.", { fields: { url: "Enter a link" } }) });
  const screen = mountPaste(root, { api, go: () => assert.fail("nothing was added") });
  type(field(root, "Company"), "Oakmoss Labs");
  await click(root, "Add this job");
  assert.equal(screen.unsaved(), true);
});

test("a card on the home page says how long the role stays, once to a screen reader", () => {
  const card = spotlightListingCard(listing(), NOW, { marks: createMarks(null), onMark() {} });
  assert.match(text(card), /13 days left/);
  assert.equal(all(card, (el) => /13 days left/.test(el.getAttribute?.("aria-label") ?? "")).length, 0);
});
