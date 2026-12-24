import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { createMarks } from "../../src/app/marks.js";
import { mountListing, overlap } from "../../src/review/review.js";
import { detail, fakeApi, listing, NOW, person, Problem } from "../support/data.js";
import { all, button, click, field, fire, installDom, settle, text } from "../support/dom.js";

let root;
let copied;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
  copied = [];
});
const editors = [];
const loadEditor = async () => (element, options) => {
  editors.push(options);
  return { flush: async () => {}, destroy() {} };
};
const mount = (api, extra = {}) =>
  mountListing(root, {
    api,
    id: 1,
    now: () => NOW,
    poll: async () => {},
    copy: async (value) => copied.push(value),
    loadEditor,
    ...extra,
  });
const cards = () => all(root, "article");
const team = person({
  id: 12,
  name: "Ines Okonjo-Hale",
  role_text: "Engineering manager",
  label: "team",
  confidence: "low",
  excerpt: "Ines Okonjo-Hale leads the platform team",
  company_confirmed: false,
  email: null,
  email_alternate: null,
  email_sources: [],
  no_guess_reason: "the name is not a plain first and last name",
});

test("finding contacts shows one card per person, recruiter first", async () => {
  const { api } = fakeApi({
    listing: detail(),
    research: detail({ people: [person(), team] }),
  });
  mount(api);
  await settle();
  assert.match(text(root), /13 days left/);
  await click(root, "Find contacts");
  assert.equal(cards().length, 2);
  const [first, second] = cards().map(text);
  assert.match(first, /Suspected recruiter/);
  assert.match(first, /Marisol Fennimore/);
  assert.match(first, /Early talent recruiter/);
  assert.match(first, /Shown because/);
  assert.match(first, /High confidence/);
  assert.match(first, /marisol\.fennimore@brightloom\.example\.test/);
  assert.match(first, /unverified/);
  assert.match(first, /Second option/);
  assert.match(first, /Confirmed on the company's site/);
  assert.match(second, /Not confirmed by the company/);
  assert.match(second, /Low confidence/);
  assert.match(second, /No email guess: the name is not a plain first and last name/);
  assert.equal(text(all(cards()[0], "blockquote")[0]), person().excerpt);
  const source = button(cards()[0], "Source: brightloom.example.test");
  assert.equal(source.getAttribute("href"), "https://brightloom.example.test/team");
});

test("copy copies exactly the address", async () => {
  const { api } = fakeApi({ listing: detail({ people: [person()] }) });
  mount(api);
  await settle();
  await click(root, "Copy marisol.fennimore@brightloom.example.test");
  assert.deepEqual(copied, ["marisol.fennimore@brightloom.example.test"]);
  assert.match(text(cards()[0]), /Copied/);
  assert.ok(all(cards()[0], "svg").length > 0);
  // The status line says it too, so a screen reader announces it.
  const said = all(cards()[0], (el) => el.getAttribute("role") === "status").map(text);
  assert.ok(said.includes("Copied."));
});

test("an address can be marked as worked and stays labelled unverified", async () => {
  const { api, calls } = fakeApi({
    listing: detail({ people: [person()] }),
    markGuess: { person: person({ guess_status: "confirmed" }) },
  });
  mount(api);
  await settle();
  await click(root, "This address worked");
  assert.deepEqual(calls.at(-1), ["markGuess", 11, "confirmed"]);
  assert.match(text(cards()[0]), /You marked this address as working/);
  assert.match(text(cards()[0]), /unverified/);
  assert.equal(all(root, (el) => text(el) === "This address worked").length, 0);
});

test("a wrong address gives way to the second option", async () => {
  const { api } = fakeApi({
    listing: detail({ people: [person()] }),
    markGuess: {
      person: person({ email: "mfennimore@brightloom.example.test", email_alternate: null }),
    },
  });
  mount(api);
  await settle();
  await click(root, "Wrong address");
  const shown = text(cards()[0]);
  assert.match(shown, /mfennimore@/);
  assert.doesNotMatch(shown, /marisol\.fennimore@/);
  assert.match(shown, /Try this one next/);
});

test("says when the format sources disagree, and only then", async () => {
  const { api } = fakeApi({
    listing: detail({
      people: [
        person({ email_sources_agree: false }),
        person({ id: 12, label: "team" }),
        person({ id: 13, label: "team", email_sources_agree: null }),
      ],
    }),
  });
  mount(api);
  await settle();
  assert.deepEqual(
    cards().map((card) => /sources disagree/.test(text(card))),
    [true, false, false],
  );
});

test("says how many sources a format guess rests on", async () => {
  const one = ["https://formats.example.test/a"];
  const { api } = fakeApi({
    listing: detail({ people: [person({ email_sources: one }), person({ id: 12, label: "team" })] }),
  });
  mount(api);
  await settle();
  assert.match(text(cards()[0]), /Address format from one source: formats\.example\.test/);
  assert.match(text(cards()[1]), /from 2 sources: formats\.example\.test and directory/);
});

test("removing a person asks first, then removes them", async () => {
  const { api, calls } = fakeApi({
    listing: detail({ people: [person(), team] }),
    optOut: { removed: true },
  });
  mount(api);
  await settle();
  await click(cards()[0], "Remove this person");
  assert.equal(calls.length, 1);
  assert.match(text(cards()[0]), /will not come back/);
  await click(cards()[0], "Yes, remove");
  assert.deepEqual(calls[1], ["optOut", 11]);
  assert.equal(cards().length, 1);
  assert.doesNotMatch(text(root), /Marisol Fennimore/);
});

test("a person is saved only when Save is clicked, and the card then says so", async () => {
  const { api, calls } = fakeApi({
    listing: detail({ people: [person(), team] }),
    savePerson: { saved: {} },
  });
  mount(api);
  await settle();
  assert.equal(calls.length, 1, "opening the role saves nobody");
  await click(root, "Save Marisol Fennimore");
  assert.deepEqual(calls[1], ["savePerson", 11]);
  assert.match(text(cards()[0]), /Saved to this computer/);
  assert.equal(button(cards()[0], "On your saved list").getAttribute("href"), "#/saved");
  assert.ok(button(cards()[1], "Save Ines Okonjo-Hale"), "the other person is not saved");
});

test("someone already saved is shown as saved, with nothing left to click", async () => {
  const { api } = fakeApi({ listing: detail({ people: [person({ saved: true })] }) });
  mount(api);
  await settle();
  assert.ok(button(root, "On your saved list"));
  assert.throws(() => button(root, "Save Marisol Fennimore"));
});

test("a failed action says so beside the person and changes nothing", async () => {
  const { api } = fakeApi({
    listing: detail({ people: [person()] }),
    markGuess: new Problem("Medici is not running."),
  });
  mount(api);
  await settle();
  await click(root, "This address worked");
  assert.match(text(cards()[0]), /Medici is not running/);
  assert.equal(button(root, "This address worked").disabled, false);
});

test("a search that finds nobody says so", async () => {
  const { api } = fakeApi({ listing: detail(), research: detail() });
  mount(api);
  await settle();
  await click(root, "Find contacts");
  assert.match(text(root), /Nobody found/);
  button(root, "Look again");
});

test("a failed search keeps the button and says why", async () => {
  const { api } = fakeApi({
    listing: detail(),
    research: new Problem("Finding contacts is not available yet."),
  });
  mount(api);
  await settle();
  await click(root, "Find contacts");
  assert.match(text(root), /Finding contacts is not available yet/);
  assert.equal(button(root, "Find contacts").disabled, false);
});

test("a search still running after a reload is picked up", async () => {
  let asked = 0;
  const { api } = fakeApi({
    listing: () => {
      asked += 1;
      return asked < 3 ? detail({ researching: true }) : detail({ people: [person()] });
    },
  });
  mount(api);
  await settle();
  await settle();
  assert.equal(cards().length, 1);
});

test("a listing that is gone says so and leads back", async () => {
  const { api } = fakeApi({ listing: new Problem("This listing has been removed.") });
  mount(api);
  await settle();
  assert.match(text(root), /This listing has been removed/);
  assert.equal(button(root, "All listings").getAttribute("href"), "#/");
});

test("the editor is mounted for the recruiter, or for the person chosen", async () => {
  editors.length = 0;
  const { api } = fakeApi({ listing: detail({ people: [person(), team] }) });
  mount(api);
  await settle();
  assert.deepEqual(editors.at(-1), { listingId: 1, personId: 11, api });
  await click(root, "Write to Ines Okonjo-Hale");
  assert.equal(editors.at(-1).personId, 12);
});

test("server text is shown as text", async () => {
  const nasty = "<img src=x onerror=alert(1)>";
  const { api } = fakeApi({
    listing: detail({
      listing: listing({ title: nasty, description: nasty }),
      people: [person({ name: nasty, excerpt: nasty })],
    }),
  });
  mount(api);
  await settle();
  assert.equal(all(root, "img").length, 0);
  assert.ok(text(root).includes(nasty));
});

function memoryMarks() {
  const data = {};
  return createMarks({ getItem: (key) => data[key] ?? null, setItem: (key, value) => (data[key] = value) });
}

test("the skills panel counts the posting's skills against your facts, and links to them", async () => {
  const { api } = fakeApi({
    listing: detail({
      listing: { ...listing(), description: "You will use Python, SQL and Docker every day." },
    }),
  });
  mount(api, { loadFacts: async () => ({ tools: ["Python", "SQL"] }), marks: memoryMarks() });
  await settle();
  const words = text(root);
  assert.match(words, /2 of 3 skills named in the posting are in your facts/);
  assert.match(words, /Matched in your facts Python SQL Missing from your facts Docker/);
  assert.equal(button(root, "Your facts").getAttribute("href"), "#/facts");
  assert.doesNotMatch(words, /%/);
});

test("without your facts, the panel asks for them instead of guessing", async () => {
  const { api } = fakeApi({ listing: detail() });
  mount(api, { marks: memoryMarks() });
  await settle();
  assert.match(text(root), /Add your skills on Your facts/);
});

test("the stage bar can save the role beside the stage picker", async () => {
  const { api } = fakeApi({ listing: detail() });
  const marks = memoryMarks();
  mount(api, { marks });
  await settle();
  const saves = all(root, (el) => el.tagName === "BUTTON" && text(el) === "Save");
  assert.equal(saves.length, 2);
  await fire(saves.at(-1), "click");
  assert.equal(marks.has("saved", 1), true);
});

test("the application stage is set from the bar, and Medici says it never applies", async () => {
  const { api } = fakeApi({ listing: detail() });
  const marks = memoryMarks();
  const seen = [];
  mount(api, { marks, onMark: (kind) => seen.push(kind) });
  await settle();
  assert.match(text(root), /Medici never applies for you/);
  const interviewing = all(
    root,
    (el) => el.tagName === "BUTTON" && el.getAttribute("role") === "radio" && text(el).includes("Interviewing"),
  )[0];
  await fire(interviewing, "click");
  assert.equal(marks.stageOf(1), "interviewing");
  assert.deepEqual(seen, ["stage"]);
});

test("the overlap tier says how many named skills you have, in three plain words", () => {
  assert.deepEqual(overlap(3, 4), { tone: "strong", label: "Strong overlap" });
  assert.deepEqual(overlap(1, 3), { tone: "good", label: "Some overlap" });
  assert.deepEqual(overlap(1, 5), { tone: "warn", label: "Little overlap" });
  assert.equal(overlap(0, 0), null);
});

test("both Save buttons on a role page change together", async () => {
  const { api } = fakeApi({ listing: detail() });
  const marks = memoryMarks();
  mount(api, { marks });
  await settle();
  const saves = () => all(root, (el) => el.tagName === "BUTTON" && /\bbookmark-btn\b/.test(el.getAttribute("class") ?? ""));
  assert.equal(saves().length, 2);
  await fire(saves()[0], "click");
  assert.deepEqual(saves().map(text), ["Saved", "Saved"]);
  await fire(saves()[1], "click");
  assert.deepEqual(saves().map(text), ["Save", "Save"]);
  assert.equal(marks.has("saved", 1), false);
});

test("the stage buttons are one radio group: Tab reaches the chosen one, arrows move it", async () => {
  const { api } = fakeApi({ listing: detail() });
  const marks = memoryMarks();
  mount(api, { marks });
  await settle();
  const radios = () => all(root, (el) => el.getAttribute("role") === "radio");
  const group = all(root, (el) => el.getAttribute("role") === "radiogroup")[0];
  assert.deepEqual(radios().map((el) => el.getAttribute("tabindex")), ["0", "-1", "-1", "-1", "-1"]);
  await fire(group, "keydown", { key: "ArrowRight" });
  assert.equal(marks.stageOf(1), "applied");
  assert.equal(document.activeElement, radios()[1]);
  assert.equal(radios()[1].getAttribute("tabindex"), "0");
  await fire(group, "keydown", { key: "End" });
  assert.equal(marks.stageOf(1), "closed");
  await fire(group, "keydown", { key: "ArrowRight" });
  assert.equal(marks.stageOf(1), null);
  await fire(group, "keydown", { key: "ArrowLeft" });
  assert.equal(marks.stageOf(1), "closed");
});
