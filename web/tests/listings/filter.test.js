import assert from "node:assert/strict";
import { test } from "node:test";

import {
  activeFilterParts,
  filterListings,
  filtersAreNarrowed,
  fitsPreferences,
  isNew,
  placesOf,
  preferenceParts,
} from "../../src/listings/filter.js";
import { listing } from "../support/data.js";

const rows = [
  listing({ id: 1, posted_at: "2026-12-10T00:00:00+00:00", locations: ["Montréal, QC"] }),
  listing({
    id: 2,
    posted_at: "2026-12-20T00:00:00+00:00",
    company: "Copperleaf Robotics",
    source: "canadian",
    locations: ["Remote in Canada"],
    contact_count: 3,
  }),
  listing({ id: 3, posted_at: null, source: "pasted", added_at: "2026-12-15T00:00:00+00:00" }),
];
const ids = (filters) => filterListings(rows, filters).map((row) => row.id);

test("newest first; a job without a posting date counts from the day it was added", () => {
  assert.deepEqual(ids({}), [2, 3, 1]);
});

test("search looks at title, company and place, ignoring case and accents", () => {
  assert.deepEqual(ids({ query: "montreal" }), [1]);
  assert.deepEqual(ids({ query: "copperleaf INTERN" }), [2]);
  assert.deepEqual(ids({ query: "nothing like it" }), []);
});

test("filters by place, source and found contacts, together", () => {
  assert.deepEqual(ids({ place: "Ontario" }), [3]);
  assert.deepEqual(ids({ place: "Remote" }), [2]);
  assert.deepEqual(ids({ source: "canadian" }), [2]);
  assert.deepEqual(ids({ found: true }), [2]);
  assert.deepEqual(ids({ found: true, place: "Quebec" }), []);
});

test("places are read from the forms sources use", () => {
  const places = (location) => [...placesOf(listing({ locations: [location] }))];
  assert.deepEqual(places("Toronto, ON, Canada"), ["Ontario"]);
  assert.deepEqual(places("Toronto, Ontario"), ["Ontario"]);
  assert.deepEqual(places("Québec City, Québec"), ["Quebec"]);
  assert.deepEqual(places("Remote - Canada"), ["Remote"]);
  assert.deepEqual(places("Vancouver, BC (Remote)"), ["Remote", "British Columbia"]);
  assert.deepEqual(places("Canada"), ["Elsewhere in Canada"]);
  assert.deepEqual(places("On-site"), ["Elsewhere in Canada"]);
});

test("posted within keeps recent roles; ending soon puts the fewest days left first", () => {
  const now = new Date("2026-12-21T00:00:00Z");
  const near = (filters) => filterListings(rows, filters, now).map((row) => row.id);
  assert.deepEqual(near({ within: 3 }), [2]);
  assert.deepEqual(near({ within: 7 }), [2, 3]);
  const timed = [
    listing({ id: 7, days_left: 9 }),
    listing({ id: 8, days_left: 2 }),
    listing({ id: 9, days_left: 13 }),
  ];
  assert.deepEqual(filterListings(timed, { order: "ending" }).map((row) => row.id), [8, 7, 9]);
});

test("active filter parts name what is narrowed", () => {
  assert.deepEqual(activeFilterParts({}), []);
  assert.deepEqual(activeFilterParts({ query: "  data  " }), ['search “data”']);
  assert.deepEqual(activeFilterParts({ place: "Ontario", found: true }), [
    "Ontario",
    "with contacts found",
  ]);
  assert.deepEqual(filtersAreNarrowed({ order: "ending" }), true);
});

test("a role is new for two days after it was posted", () => {
  const now = new Date("2026-12-21T12:00:00Z");
  assert.equal(isNew(listing({ posted_at: "2026-12-20T00:00:00Z" }), now), true);
  assert.equal(isNew(listing({ posted_at: "2026-12-18T00:00:00Z" }), now), false);
});

const fits = (over, preferences) => fitsPreferences(listing(over), preferences);

test("a saved place is a city, a province or both, in any way of writing it", () => {
  const at = (...locations) => ({ locations });
  for (const place of ["Toronto, ON", "toronto", "Ontario", "ON", "Toronto, Ontario", "Canada"]) {
    assert.equal(fits(at("Toronto, ON"), { places: [place] }), true, place);
  }
  for (const place of ["Ottawa", "Ottawa, ON", "BC", "British Columbia", "Toronto, BC"]) {
    assert.equal(fits(at("Toronto, ON"), { places: [place] }), false, place);
  }
  assert.equal(fits(at("Montréal, QC"), { places: ["Montreal"] }), true);
  assert.equal(fits(at("St. John's, NL"), { places: ["Newfoundland"] }), true);
  assert.equal(fits(at("Ottawa, ON", "Vancouver, BC"), { places: ["Vancouver"] }), true);
});

test("a role that names no place is not left out by a place", () => {
  assert.equal(fits({ locations: [] }, { places: ["Toronto"] }), true);
  assert.equal(fits({ locations: ["Canada"] }, { places: ["Toronto"] }), true);
  assert.equal(fits({ locations: [] }, { remote: "on_site" }), true);
});

test("remote roles fit any place, unless only one kind is wanted", () => {
  const remote = { locations: ["Remote in Canada"] };
  const both = { locations: ["Remote", "Halifax, NS"] };
  assert.equal(fits(remote, { places: ["Toronto"], remote: "any" }), true);
  assert.equal(fits(remote, { places: ["Toronto"], remote: "remote" }), true);
  assert.equal(fits(remote, { remote: "on_site" }), false);
  assert.equal(fits(both, { places: ["Halifax"], remote: "on_site" }), true);
  assert.equal(fits(both, { places: ["Toronto"], remote: "on_site" }), false);
  assert.equal(fits({ locations: ["Toronto, ON"] }, { remote: "remote" }), false);
});

test("words to look for may go on, words to hide are whole", () => {
  const title = (words) => ({ title: words });
  assert.equal(fits(title("Data Engineering Internship"), { show_words: ["intern"] }), true);
  assert.equal(fits(title("HTML developer"), { show_words: ["ML"] }), false);
  assert.equal(fits(title("C++ developer"), { show_words: ["data", "c++"] }), true);
  assert.equal(fits(title("Senior developer"), { hide_words: ["senior"] }), false);
  assert.equal(fits(title("Leadership program"), { hide_words: ["lead"] }), true);
  assert.equal(fits(title("Tech Leads"), { show_words: ["tech"], hide_words: ["lead"] }), false);
});

test("the preferences that leave roles out are said in words", () => {
  assert.deepEqual(preferenceParts({ remote: "any", sign_off: "Best,", theme: "dark" }), []);
  assert.deepEqual(
    preferenceParts({ places: ["Toronto, ON"], remote: "any", show_words: ["data"], hide_words: ["senior"] }),
    ["Toronto, ON; or remote", "titles with data", "no titles with senior"],
  );
  assert.deepEqual(preferenceParts({ places: ["Toronto, ON"], remote: "remote" }), ["remote only"]);
});
