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
  assert.ok(!calls.some(([name]) => name === "optOut"));
  assert.match(text(cards()[0]), /will not come back/);
  await click(cards()[0], "Yes, remove");
  assert.deepEqual(calls.at(-1), ["optOut", 11]);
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
  assert.ok(!calls.some(([name]) => name === "savePerson"), "opening the role saves nobody");
  await click(root, "Save Marisol Fennimore");
  assert.deepEqual(calls.at(-1), ["savePerson", 11]);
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
  assert.equal(editors.at(-1).listingId, 1);
  assert.equal(editors.at(-1).personId, 11);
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

test("a job whose text was left out says why, names nobody and links to the posting", async () => {
  const left = listing({ description: null, description_left_out: true });
  const { api } = fakeApi({ listing: detail({ listing: left }) });
  mount(api);
  await settle();
  assert.match(text(root), /Medici did not keep this job's description, because it mentions someone who asked not to appear in Medici/);
  assert.equal(button(root, "original posting").getAttribute("href"), left.url);
});

test("a job that never had a text is not said to have lost it", async () => {
  const { api } = fakeApi({ listing: detail({ listing: listing({ description: null, description_left_out: false }) }) });
  mount(api);
  await settle();
  assert.doesNotMatch(text(root), /asked not to appear/);
});

function memoryMarks() {
  const data = {};
  return createMarks({ getItem: (key) => data[key] ?? null, setItem: (key, value) => (data[key] = value) });
}

const FIT = {
  basis: "description",
  asked: [
    { skill: "Python", have: true },
    { skill: "SQL", have: true },
    { skill: "Docker", have: false },
  ],
  items: [],
};

test("the header and the panel give the same count of skills, both from the server", async () => {
  const { api, calls } = fakeApi({ listing: detail(), fit: FIT });
  mount(api, { marks: memoryMarks() });
  await settle();
  assert.deepEqual(calls.filter(([name]) => name === "fit"), [["fit", 1]]);
  const words = text(root);
  assert.match(words, /2 of 3 skills named in the posting are in your profile/);
  assert.match(words, /Skills you have 2 of 3/);
  assert.match(words, /In your profile Python SQL Not in your profile Docker/);
  assert.equal(button(root, "your skills").getAttribute("href"), "#/profile/skills");
  assert.doesNotMatch(words, /%/);
});

test("with an empty profile the panel leads to the profile and to filling it from a resume", async () => {
  const problem = new Problem("Add your own facts first.", { code: "facts_needed" });
  const { api } = fakeApi({ listing: detail(), fit: problem });
  mount(api, { marks: memoryMarks() });
  await settle();
  assert.match(text(root), /Your profile is empty/);
  assert.equal(button(root, "Paste or upload a resume").getAttribute("href"), "#/profile/import");
  assert.equal(button(root, "Open your profile").getAttribute("href"), "#/profile");
  assert.match(text(root), /13 days left/);
});

test("a profile known to be empty is not sent to be compared", async () => {
  const { api, calls } = fakeApi({ listing: detail(), fit: FIT });
  const empty = { education: [], experience: [], projects: [], skills: { languages: [], certificates: ["First Aid"] } };
  mount(api, { marks: memoryMarks(), loadProfile: async () => empty });
  await settle();
  assert.match(text(root), /Your profile is empty/);
  assert.ok(!calls.some(([name]) => name === "fit"));
});

test("when the comparison fails the rest of the role still opens", async () => {
  const { api } = fakeApi({ listing: detail(), fit: new Problem("No.") });
  mount(api, { marks: memoryMarks(), loadProfile: async () => { throw new Error("no"); } });
  await settle();
  assert.match(text(root), /could not compare this role/);
  assert.ok(button(root, "Find contacts"));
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

/** A stand-in for matchMedia: is the page one column, as on a phone? */
function screenWidth(matches) {
  const listeners = new Set();
  return {
    matches,
    addEventListener: (_, listener) => listeners.add(listener),
    removeEventListener: (_, listener) => listeners.delete(listener),
    become(next) {
      this.matches = next;
      listeners.forEach((listener) => listener());
    },
    get listeners() {
      return listeners.size;
    },
  };
}
const tabs = () => all(root, (el) => el.getAttribute("role") === "tab");
const panels = () => all(root, (el) => el.getAttribute("role") === "tabpanel");

test("on a phone a role has People and Resume tabs, one open at a time", async () => {
  const { api } = fakeApi({ listing: detail({ people: [person()] }) });
  mount(api, { phone: screenWidth(true) });
  await settle();
  assert.equal(all(root, (el) => el.getAttribute("role") === "tablist").length, 1);
  const tabEls = tabs();
  assert.deepEqual(
    tabEls.map(text),
    ["Overview & fit", "People & proof", "Drafts & resume"],
  );
  const [overview, people, drafts] = tabEls;
  assert.equal(panels().length, 1);
  assert.equal(panels()[0].getAttribute("id"), overview.getAttribute("aria-controls"));
  await fire(people, "click");
  assert.equal(people.getAttribute("aria-selected"), "true");
  assert.equal(cards().length, 1);
  await fire(drafts, "click");
  assert.equal(drafts.getAttribute("aria-selected"), "true");
  assert.equal(cards().length, 0);
});

test("the tabs work from the keyboard: arrows, Home and End, with one Tab stop", async () => {
  const { api } = fakeApi({ listing: detail() });
  mount(api, { phone: screenWidth(true) });
  await settle();
  const [overview, people, drafts] = tabs();
  const list = all(root, (el) => el.getAttribute("role") === "tablist")[0];
  const press = (key) => fire(list, "keydown", { key });
  const open = () => tabs().filter((tab) => tab.getAttribute("tabindex") === "0");
  overview.focus();
  for (const [key, tab] of [
    ["ArrowRight", people],
    ["ArrowRight", drafts],
    ["ArrowRight", overview],
    ["ArrowLeft", drafts],
    ["Home", overview],
    ["End", drafts],
  ]) {
    await press(key);
    assert.ok(document.activeElement === tab, key);
    assert.equal(tab.getAttribute("aria-selected"), "true", key);
    assert.ok(open().length === 1 && open()[0] === tab, key);
  }
});

test("on a phone, writing to a person opens the tab that holds the drafts", async () => {
  const { api } = fakeApi({ listing: detail({ people: [person()] }) });
  mount(api, { phone: screenWidth(true) });
  await settle();
  await fire(tabs()[1], "click");
  await click(root, "Write to Marisol Fennimore");
  assert.equal(tabs()[2].getAttribute("aria-selected"), "true");
  assert.equal(document.activeElement.getAttribute("aria-label"), "Drafts");
});

test("on a computer both parts show and there are no tabs, also after the window grows", async () => {
  const { api } = fakeApi({ listing: detail({ people: [person()] }) });
  const phone = screenWidth(false);
  const screen = mount(api, { phone });
  await settle();
  assert.equal(tabs().length, 0);
  assert.equal(panels().length, 0);
  phone.become(true);
  await fire(tabs()[2], "click");
  assert.equal(cards().length, 0);
  phone.become(false);
  assert.equal(tabs().length, 0);
  assert.equal(panels().length, 0);
  assert.equal(cards().length, 1);
  assert.ok(all(root, (el) => el.getAttribute("aria-label") === "People to contact").length);
  screen.destroy();
  assert.equal(phone.listeners, 0);
});

test("a confirmed address says so first, then that Medici has not verified it", async () => {
  const { api } = fakeApi({
    listing: detail({ people: [person({ guess_status: "confirmed" }), { ...team, email: "a.b@example.test" }] }),
  });
  mount(api);
  await settle();
  const [worked, guessed] = cards().map((card) =>
    all(card, (el) => el.getAttribute?.("class") === "address-note").map(text)[0],
  );
  assert.match(worked, /^You marked this address as working\s*unverified by Medici$/);
  assert.match(guessed, /^unverified$/);
});

test("the role list hears how many people there are after a search and a removal", async () => {
  const { api } = fakeApi({
    listing: detail(),
    research: detail({ people: [person(), team] }),
    optOut: {},
  });
  const heard = [];
  mount(api, { onPeople: (id, count) => heard.push([id, count]) });
  await settle();
  await click(root, "Find contacts");
  assert.deepEqual(heard.at(-1), [1, 2]);
  await click(cards()[0], "Remove this person");
  await click(cards()[0], "Yes, remove");
  assert.deepEqual(heard.at(-1), [1, 1]);
});

test("a button under the title says the stage and goes to its picker", async () => {
  const { api } = fakeApi({ listing: detail() });
  const marks = createMarks(null);
  mount(api, { marks });
  await settle();
  assert.ok(button(root, "Stage: Not applied"));
  await click(root, "Interviewing");
  await click(root, "Stage: Interviewing");
  assert.equal(document.activeElement.getAttribute("role"), "radio");
  assert.equal(text(document.activeElement), "Interviewing");
});

test("a quote is shown exactly as it is stored", async () => {
  const excerpt = 'She said "hello,  world" and left it un';
  const { api } = fakeApi({ listing: detail({ people: [person({ excerpt })] }) });
  mount(api);
  await settle();
  const quotes = all(root, "blockquote").map((el) => el.textContent);
  assert.deepEqual([...new Set(quotes)], [excerpt]);
});

test("with nowhere to look the reason is said, with a link to Keys, and not that nobody was found", async () => {
  const { api } = fakeApi({
    listing: detail(),
    research: new Problem("No web search is chosen. Add an Anthropic or OpenAI key.", { code: "no_web_search" }),
  });
  mount(api);
  await settle();
  await click(root, "Find contacts");
  assert.match(text(root), /No web search is chosen\. Add an Anthropic or OpenAI key\./);
  assert.doesNotMatch(text(root), /Nobody found/);
  assert.equal(button(root, "Open Keys").getAttribute("href"), "#/profile/keys");
});
