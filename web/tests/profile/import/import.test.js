import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mount, newPart, withAdded } from "../../../src/profile/import.js";
import { mountProfile } from "../../../src/profile/index.js";
import { Problem } from "../../support/data.js";
import { all, button, click, field, fire, installDom, settle, text, type } from "../../support/dom.js";
import { job, profile, server } from "../facts/fake.js";

const PASTED = "Wren Talbot-Ashe\nLarkspur Mill, Tester, 2025";
const CLEAN = "[removed]\nLarkspur Mill, Tester, 2025";
const EMPTY = { languages: [], frameworks: [], tools: [], other: [], certificates: [], spoken: [] };
const NEW_JOB = job("Larkspur Mill", { title: "Tester", start: "2025", bullets: ["Tested looms"] });
const SUGGESTIONS = [
  { section: "experience", value: NEW_JOB, from: "Larkspur Mill, Tester, 2025" },
  { section: "experience", value: job("Oakmoss Labs", { title: "Intern" }), from: "Oakmoss Labs" },
  {
    section: "skills",
    value: { ...EMPTY, languages: ["python", "Rust"], spoken: ["Welsh"] },
    from: "Python, Rust, Welsh",
  },
];

let root;
beforeEach(() => {
  root = installDom().createElement("div");
});

function start({ from = profile(), suggestions = SUGGESTIONS, dropped = 0, ...answers } = {}) {
  const fake = server(from, {
    suggestProfile: (_text, _name, options) =>
      options?.send ? { suggestions, dropped } : { will_send: CLEAN },
    ...answers,
  });
  const screen = mount(root, { api: fake.api, sections: ["experience", "skills", "keys"] });
  return { ...fake, screen, asked: () => fake.calls.filter(([name]) => name === "suggestProfile") };
}
const boxes = () => all(root, (el) => el.getAttribute("type") === "checkbox");
const tick = async (n) => {
  boxes()[n].checked = true;
  await fire(boxes()[n], "change");
};
async function suggested(options) {
  const opened = start(options);
  await settle();
  await type(field(root, "The text of your resume"), PASTED);
  await click(root, "Take out my details");
  await click(root, "Get suggestions");
  return opened;
}

test("it is in the profile menu, and Overview still opens first", () => {
  const { api } = server();
  mountProfile(root, { api, go() {} });
  assert.equal(button(root, "Fill from a resume").getAttribute("href"), "#/profile/import");
  assert.equal(text(all(root, "h1")[0]), "Your profile");
});

test("the exact text is shown before anything goes to the model", async () => {
  const { asked, screen } = start();
  await settle();
  assert.equal(screen.unsaved(), false);
  await type(field(root, "The text of your resume"), PASTED);
  assert.equal(screen.unsaved(), true);
  await click(root, "Take out my details");
  assert.deepEqual(asked(), [["suggestProfile", PASTED, "Wren Talbot-Ashe"]]);
  assert.equal(all(root, "pre")[0].textContent, CLEAN);
  assert.equal(screen.unsaved(), true);
  await click(root, "Get suggestions");
  assert.deepEqual(asked()[1], ["suggestProfile", CLEAN, "Wren Talbot-Ashe", { send: true }]);
});

test("a name is asked for first when the profile has none", async () => {
  const from = profile();
  from.about.name = "";
  const { asked } = start({ from });
  await settle();
  await type(field(root, "The text of your resume"), PASTED);
  await click(root, "Take out my details");
  assert.deepEqual(asked(), []);
  assert.match(text(root), /Enter your name/);
  assert.equal(document.activeElement, field(root, "Your name"));
  await type(field(root, "Your name"), "Wren Talbot-Ashe");
  await click(root, "Take out my details");
  assert.deepEqual(asked(), [["suggestProfile", PASTED, "Wren Talbot-Ashe"]]);
});

test("the text can be changed after seeing what would go", async () => {
  const { asked } = start();
  await settle();
  await type(field(root, "The text of your resume"), PASTED);
  await click(root, "Take out my details");
  await click(root, "Change the text");
  assert.equal(field(root, "The text of your resume").value, PASTED);
  assert.equal(asked().length, 1);
});

test("suggestions start without a tick, beside their line, and nothing is saved by itself", async () => {
  const { saves } = await suggested({ dropped: 2 });
  assert.equal(boxes().length, 3);
  assert.ok(boxes().every((box) => !box.checked));
  assert.match(text(root), /From your text: Larkspur Mill, Tester, 2025/);
  assert.match(text(root), /left out 2 pieces/);
  await click(root, "Add what I ticked");
  assert.deepEqual(saves(), []);
  assert.match(text(root), /Tick at least one/);
});

test("only what is ticked is added, after what is there, with the version in use", async () => {
  const { saves, state, screen } = await suggested();
  const before = structuredClone(state.profile);
  await tick(0);
  await tick(2);
  assert.equal(screen.unsaved(), true);
  await click(root, "Add what I ticked");
  assert.deepEqual(saves().map(([, section, version]) => [section, version]), [["experience", 7], ["skills", 8]]);
  assert.deepEqual(state.profile.experience, [...before.experience, NEW_JOB]);
  assert.deepEqual(state.profile.skills.languages, ["Python", "Go", "Rust"]);
  assert.deepEqual(state.profile.skills.spoken, ["French", "Welsh"]);
  assert.match(text(root), /Added 2 suggestions/);
  assert.equal(button(root, "Experience").getAttribute("href"), "#/profile/experience");
  assert.equal(screen.unsaved(), false);
});

test("what is already in the profile cannot be ticked", async () => {
  await suggested();
  assert.equal(boxes()[0].disabled, false);
  assert.equal(boxes()[1].disabled, true);
  assert.match(text(root), /Already in your profile/);
});

test("when another tab saved first the ticks stay, and can be added to the latest profile", async () => {
  const { state, saves } = await suggested();
  await tick(0);
  const theirs = job("Saltmarsh Radio");
  state.profile = { ...state.profile, version: 12, experience: [theirs] };
  await click(root, "Add what I ticked");
  assert.match(text(root), /Your ticks are still here/);
  assert.equal(boxes()[0].checked, true);
  assert.deepEqual(state.profile.experience, [theirs]);
  await click(root, "Add them to the latest profile");
  assert.deepEqual(state.profile.experience, [theirs, NEW_JOB]);
  assert.equal(saves().at(-1)[2], 12);
});

test("a refused save keeps the ticks and says why", async () => {
  await suggested({
    saveProfile: () => new Problem("Some of this needs fixing.", { code: "invalid", fields: { experience: "Up to 100 items" } }),
  });
  await tick(0);
  await click(root, "Add what I ticked");
  assert.match(text(root), /Not added\./);
  assert.match(text(root), /Up to 100 items/);
  assert.equal(boxes()[0].checked, true);
});

test("a missing key points to the Keys section and keeps the text", async () => {
  const { screen } = await suggested({
    suggestProfile: (_text, _name, options) =>
      options?.send
        ? new Problem("The model is not set up.", { code: "model_not_set_up" })
        : { will_send: CLEAN },
  });
  assert.equal(button(root, "Add your Anthropic key").getAttribute("href"), "#/profile/keys");
  assert.equal(screen.unsaved(), true);
});

test("a second click while the model works asks only once", async () => {
  let answer;
  const { asked } = start({
    suggestProfile: (_text, _name, options) =>
      options?.send ? new Promise((resolve) => (answer = resolve)) : { will_send: CLEAN },
  });
  await settle();
  await type(field(root, "The text of your resume"), PASTED);
  await click(root, "Take out my details");
  await click(root, "Get suggestions");
  await click(root, "Get suggestions");
  assert.equal(asked().length, 2);
  answer({ suggestions: [], dropped: 0 });
  await settle();
  assert.match(text(root), /No suggestions/);
});

test("the same item or skill is never added twice", () => {
  const saved = profile();
  assert.equal(newPart("experience", job("OAKMOSS  labs"), saved.experience), null);
  const second = { ...saved.education[0], degree: "MSc" };
  assert.equal(withAdded("education", second, saved.education).length, 2);
  // Git is saved as a tool, so it is not added again as another skill.
  assert.equal(newPart("skills", { ...EMPTY, other: ["git"] }, saved.skills), null);
  const twice = withAdded("skills", { ...EMPTY, languages: ["Rust"], other: ["rust"] }, saved.skills);
  assert.deepEqual([twice.languages.at(-1), twice.other], ["Rust", []]);
});
