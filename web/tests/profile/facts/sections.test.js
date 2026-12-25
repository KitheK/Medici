import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import * as about from "../../../src/profile/about.js";
import * as education from "../../../src/profile/education.js";
import * as experience from "../../../src/profile/experience.js";
import { lengthHint } from "../../../src/profile/list.js";
import * as projects from "../../../src/profile/projects.js";
import * as skills from "../../../src/profile/skills.js";
import { Problem } from "../../support/data.js";
import { all, button, click, field, fire, installDom, settle, text, type } from "../../support/dom.js";
import { job, profile, server } from "./fake.js";

let root;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
});
const open = async (section, fake = server(), context = {}) => {
  const screen = section.mount(root, { api: fake.api, ...context });
  await settle();
  return { ...fake, screen };
};
const titles = () => all(root, "h2").map(text);
const focused = () => document.activeElement.getAttribute("aria-label") ?? text(document.activeElement);

test("every section sends back exactly what it was given, alone and with its version", async () => {
  for (const [key, section, label] of [
    ["about", about, "Save about you"],
    ["education", education, "Save education"],
    ["experience", experience, "Save experience"],
    ["projects", projects, "Save projects"],
    ["skills", skills, "Save skills"],
  ]) {
    const { screen, saves } = await open(section);
    assert.equal(screen.unsaved(), false, key);
    await click(root, label);
    assert.deepEqual(saves(), [["saveProfile", key, 7, profile()[key]]]);
    assert.match(text(root), /Saved\./);
  }
});

test("a change is unsaved until it is saved, and the next save uses the new version", async () => {
  const { screen, saves } = await open(about);
  await type(field(root, "City"), "Truro");
  assert.equal(screen.unsaved(), true);
  assert.match(text(root), /Not saved yet/);
  await click(root, "Save about you");
  assert.equal(screen.unsaved(), false);
  await click(root, "Save about you");
  assert.deepEqual(saves().map(([, , version]) => version), [7, 8]);
  assert.equal(saves()[0][3].city, "Truro");
});

test("what is typed while a save is on its way still counts as unsaved", async () => {
  let finish;
  const fake = server(profile(), { saveProfile: () => new Promise((done) => (finish = done)) });
  const { screen } = await open(about, fake);
  await type(field(root, "City"), "Truro");
  await click(root, "Save about you");
  assert.equal(screen.unsaved(), true);
  await type(field(root, "City"), "Truro North");
  finish(profile({ version: 8 }));
  await settle();
  assert.equal(screen.unsaved(), true);
  assert.equal(field(root, "City").value, "Truro North");
});

test("the buttons move an item, keep the focus on it, and stop at the ends", async () => {
  const { saves } = await open(experience);
  assert.equal(button(root, "Move up Oakmoss Labs").disabled, true);
  await click(root, "Move down Oakmoss Labs");
  assert.deepEqual(titles(), ["Tidewater Press", "Oakmoss Labs", "Quillfeather"]);
  assert.equal(focused(), "Move down Oakmoss Labs");
  await click(root, "Move down Oakmoss Labs");
  assert.equal(button(root, "Move down Oakmoss Labs").disabled, true);
  assert.equal(focused(), "Move up Oakmoss Labs");
  assert.match(text(root), /It is now 3 of 3/);
  await click(root, "Save experience");
  assert.deepEqual(saves()[0][3].map(({ name }) => name), ["Tidewater Press", "Quillfeather", "Oakmoss Labs"]);
});

test("a removed item can come back where it was, until the section is saved", async () => {
  const { screen, saves } = await open(experience);
  await click(root, "Remove Tidewater Press");
  assert.equal(focused(), "Undo removing Tidewater Press");
  assert.equal(screen.unsaved(), true);
  await click(root, "Undo removing Tidewater Press");
  assert.deepEqual(titles(), ["Oakmoss Labs", "Tidewater Press", "Quillfeather"]);
  assert.equal(focused(), "Remove Tidewater Press");
  assert.equal(screen.unsaved(), false);
  await click(root, "Remove Tidewater Press");
  await click(root, "Move down Oakmoss Labs"); // past the one that is gone
  assert.deepEqual(titles(), ["Quillfeather", "Oakmoss Labs"]);
  await click(root, "Save experience");
  assert.deepEqual(saves()[0][3].map(({ name }) => name), ["Quillfeather", "Oakmoss Labs"]);
  assert.throws(() => button(root, "Undo removing Tidewater Press"));
});

test("an added item takes the focus; an empty one goes without asking", async () => {
  const { screen } = await open(education, server(profile({ education: [] })));
  await click(root, "Add a school");
  assert.equal(document.activeElement, field(root, "School"));
  assert.equal(screen.unsaved(), true);
  await click(root, "Remove School 1");
  assert.equal(focused(), "Add a school");
  assert.equal(screen.unsaved(), false);
});

test("Enter or a pasted list makes one point of each line", async () => {
  const { saves } = await open(experience, server(profile({ experience: [job("Oakmoss Labs", { bullets: ["One"] })] })));
  await type(field(root, "Point 1"), "One\nTwo\n\nThree\n");
  assert.equal(document.activeElement, field(root, "Point 4"));
  assert.equal(field(root, "Point 2").value, "Two");
  await click(root, "Move up point 3 of Oakmoss Labs");
  await click(root, "Save experience");
  assert.deepEqual(saves()[0][3][0].bullets, ["One", "Three", "Two"]);
});

test("a point says how long it is, and when that is too long", async () => {
  assert.equal(lengthHint("a"), "1 character");
  assert.equal(lengthHint("a".repeat(105)), "105 characters");
  assert.match(lengthHint("a".repeat(106)), /about two/);
  assert.match(lengthHint("a".repeat(211)), /Too long for two/);
  await open(projects);
  await type(field(root, "Point 1"), "b".repeat(220));
  assert.match(text(root), /220 characters\. Too long for two/);
});

test("working there now means no end date, and unticking brings it back", async () => {
  const { saves } = await open(experience, server(profile({ experience: [job("Oakmoss Labs", { end: "Aug 2026" })] })));
  const now = field(root, "I work here now");
  assert.equal(now.checked, false);
  now.checked = true;
  await fire(now, "input");
  assert.equal(field(root, "End").disabled, true);
  await click(root, "Save experience");
  assert.equal(saves()[0][3][0].end, "");
  assert.equal(saves()[0][3][0].current, true);
  now.checked = false;
  await fire(now, "input");
  await click(root, "Save experience");
  assert.equal(saves()[1][3][0].end, "Aug 2026");
});

test("no more than three links", async () => {
  await open(about);
  await click(root, "Add a link");
  await click(root, "Add a link");
  assert.throws(() => button(root, "Add a link"));
  await click(root, "Remove link 3");
  button(root, "Add a link");
});

test("a refused save shows each problem beside its field and keeps the text", async () => {
  const problem = new Problem("Some items need fixing.", {
    code: "invalid",
    fields: { "education.1.name": "Enter a name", "education.9.degree": "Something else" },
  });
  const { screen } = await open(education, server(profile(), { saveProfile: problem }));
  await click(root, "Add a school");
  const degree = all(root, (el) => el.tagName === "INPUT" && el.getAttribute("type") === "text");
  await type(degree.at(-4), "BA");
  await click(root, "Save education");
  assert.equal(document.activeElement.getAttribute("aria-invalid"), "true");
  assert.match(text(document.activeElement.parentNode), /School Enter a name/);
  assert.match(text(root), /Something else/);
  assert.match(text(root), /Not saved\. Some items need fixing/);
  assert.equal(degree.at(-4).value, "BA");
  assert.equal(screen.unsaved(), true);
});

test("a problem with the links as a whole shows under them", async () => {
  const said = "Each link must start with https://";
  const problem = new Problem("Fix the links.", { fields: { "about.links": said } });
  await open(about, server(profile(), { saveProfile: problem }));
  await click(root, "Save about you");
  assert.ok(text(all(root, (el) => el.getAttribute("aria-label") === "Links")[0]).includes(said));
  assert.match(text(root), /Not saved/);
});

test("when another tab saved first, the page says so and what was typed can still be saved", async () => {
  const { screen, state, saves } = await open(about);
  await type(field(root, "City"), "Truro");
  state.profile = profile({ version: 12, about: { ...profile().about, city: "Sydney" } });
  await click(root, "Save about you");
  assert.match(text(root), /saved in another tab first/);
  assert.equal(field(root, "City").value, "Truro");
  assert.equal(screen.unsaved(), true);
  await click(root, "Save what is here");
  assert.equal(saves().at(-1)[2], 12);
  assert.equal(state.profile.about.city, "Truro");
  assert.equal(screen.unsaved(), false);
  assert.doesNotMatch(text(root), /another tab/);
});

test("or let go, to see what the other tab saved", async () => {
  const { screen, state } = await open(about);
  await type(field(root, "City"), "Truro");
  state.profile = profile({ version: 12, about: { ...profile().about, city: "Sydney" } });
  await click(root, "Save about you");
  await click(root, "Discard it and show what was saved");
  assert.equal(field(root, "City").value, "Sydney");
  assert.equal(screen.unsaved(), false);
});

test("a failed load offers another try and never an empty form", async () => {
  let up = false;
  const fake = server(profile(), {
    profile: () => {
      if (!up) throw new Problem("Medici is not running.");
      return profile();
    },
  });
  const { screen } = await open(about, fake);
  assert.match(text(root), /Medici is not running/);
  assert.equal(all(root, "input").length, 0);
  assert.equal(screen.unsaved(), false);
  up = true;
  await click(root, "Try again");
  assert.equal(field(root, "City").value, "Halifax");
});

test("a link from the overview begins at the field it is about", async () => {
  await open(education, server(), { field: "0.degree" });
  assert.equal(document.activeElement, field(root, "Degree"));
  await open(projects, server(profile({ projects: [] })), { field: "" });
  assert.equal(focused(), "Add a project");
  await open(experience, server(profile({ experience: [job("Oakmoss Labs")] })), { field: "0.bullets" });
  assert.equal(focused(), "Add a point");
  await open(projects, server(profile({ projects: [] })), { field: "0.bullets" });
  assert.equal(focused(), "Add a project");
});
