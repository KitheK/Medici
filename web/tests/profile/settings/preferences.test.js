import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mount, ready } from "../../../src/profile/preferences.js";
import { fakeApi, Problem } from "../../support/data.js";
import { button, click, field, installDom, settle, text, type } from "../../support/dom.js";

const PREFERENCES = {
  places: ["Toronto, ON", "Remote"],
  remote: "any",
  show_words: ["data", "backend"],
  hide_words: ["unpaid"],
  sign_off: "Best,",
  theme: "system",
};
const profile = (over = {}, version = 7) => ({
  version,
  preferences: { ...PREFERENCES, ...over },
});

let root;
let themes;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
  themes = [];
});

async function open(answers = {}) {
  const fake = fakeApi({ profile: profile(), ...answers });
  const screen = mount(root, { api: fake.api, useTheme: (mode) => themes.push(mode) });
  await settle();
  return { ...fake, screen };
}
const choose = async (label, value) => type(field(root, label), value);

test("the section is in the menu", () => assert.equal(ready, true));

test("what is saved is shown, a place to a line because places hold commas", async () => {
  await open();
  assert.equal(field(root, "Places").value, "Toronto, ON\nRemote");
  assert.equal(field(root, "Words to look for").value, "data, backend");
  assert.equal(field(root, "Words to hide").value, "unpaid");
  assert.equal(field(root, "How emails end").value, "Best,");
  assert.equal(field(root, "Theme").value, "system");
});

test("saving sends the version it started from, then carries on from the new one", async () => {
  let version = 7;
  const { calls, screen } = await open({
    saveProfile: (_section, _version, value) => profile(value, (version += 1)),
  });
  await choose("Places", " Toronto, ON \n\n Montréal, QC\nToronto, ON");
  await choose("Words to hide", "unpaid, senior\nstaff,");
  assert.equal(screen.unsaved(), true);
  assert.match(text(root), /Not saved yet/);
  await click(root, "Save preferences");
  assert.deepEqual(calls.at(-1), [
    "saveProfile",
    "preferences",
    7,
    {
      ...PREFERENCES,
      places: ["Toronto, ON", "Montréal, QC"],
      hide_words: ["unpaid", "senior", "staff"],
    },
  ]);
  assert.equal(screen.unsaved(), false);
  assert.match(text(root), /Preferences saved/);
  await click(root, "Save preferences");
  assert.equal(calls.at(-1)[2], 8);
});

test("a theme is used only when it was chosen here and saved", async () => {
  await open({ saveProfile: (_section, version, value) => profile(value, version + 1) });
  await click(root, "Save preferences");
  assert.deepEqual(themes, [], "saving something else leaves this browser's colours alone");
  await choose("Theme", "dark");
  assert.deepEqual(themes, []);
  await click(root, "Save preferences");
  assert.deepEqual(themes, ["dark"]);
});

test("if another tab saved first, the page says so and keeps what was typed", async () => {
  const profiles = [profile(), profile({ sign_off: "Thanks," }, 9)];
  const { calls, screen } = await open({
    profile: () => profiles.shift(),
    saveProfile: (_section, version, value) =>
      version === 9
        ? profile(value, 10)
        : new Problem("The profile changed.", { code: "changed_elsewhere" }),
  });
  await choose("How emails end", "Cheers,");
  await click(root, "Save preferences");
  assert.match(text(root), /saved somewhere else/);
  assert.equal(field(root, "How emails end").value, "Cheers,");
  assert.equal(screen.unsaved(), true);
  await click(root, "Save mine");
  assert.equal(calls.at(-1)[2], 9);
  assert.equal(calls.at(-1)[3].sign_off, "Cheers,");
  assert.match(text(root), /Preferences saved/);
  assert.doesNotMatch(text(root), /somewhere else/);
});

test("or the saved ones can be shown instead", async () => {
  const profiles = [profile(), profile({ sign_off: "Thanks," }, 9)];
  const { screen } = await open({
    profile: () => profiles.shift(),
    saveProfile: new Problem("The profile changed.", { code: "changed_elsewhere" }),
  });
  await choose("How emails end", "Cheers,");
  await click(root, "Save preferences");
  await click(root, "Show what is saved");
  assert.equal(field(root, "How emails end").value, "Thanks,");
  assert.equal(screen.unsaved(), false);
});

test("if what is saved cannot be fetched, nothing typed is lost", async () => {
  const answers = [profile(), new Problem("Medici is not running.", { code: "offline" })];
  const { screen } = await open({
    profile: () => answers.shift(),
    saveProfile: new Problem("The profile changed.", { code: "changed_elsewhere" }),
  });
  await choose("How emails end", "Cheers,");
  await click(root, "Save preferences");
  await click(root, "Show what is saved");
  assert.match(text(root), /not running/);
  assert.equal(field(root, "How emails end").value, "Cheers,");
  assert.equal(screen.unsaved(), true);
  assert.ok(button(root, "Save mine"));
});

test("what is wrong is said beside its field", async () => {
  const { screen } = await open({
    saveProfile: new Problem("Check the marked fields.", {
      code: "invalid",
      fields: { "preferences.places.1": "This place is too long.", "preferences.sign_off": "Too long." },
    }),
  });
  await choose("Places", "x");
  await click(root, "Save preferences");
  assert.equal(field(root, "Places").getAttribute("aria-invalid"), "true");
  assert.equal(field(root, "How emails end").getAttribute("aria-invalid"), "true");
  assert.match(text(root), /This place is too long/);
  assert.equal(document.activeElement, field(root, "Places"));
  assert.equal(screen.unsaved(), true);
});

test("typing while a save runs is kept and still counts as unsaved", async () => {
  let answer;
  const { screen } = await open({
    saveProfile: () => new Promise((resolve) => (answer = resolve)),
  });
  await click(root, "Save preferences");
  await choose("How emails end", "Later,");
  answer(profile({}, 8));
  await settle();
  assert.equal(field(root, "How emails end").value, "Later,");
  assert.equal(screen.unsaved(), true);
  assert.match(text(root), /Not saved yet/);
});

test("a profile that cannot be loaded says so and offers another try", async () => {
  await open({ profile: new Problem("Your profile is not available yet.") });
  assert.match(text(root), /not available yet/);
  assert.ok(button(root, "Try again"));
});

/** A stand-in for theme.js: `press` is the button at the top. */
function topButton(chosen = null) {
  let told = null;
  return {
    chosenTheme: () => chosen,
    followTheme(tell) {
      told = tell;
      return () => (told = null);
    },
    press(mode) {
      chosen = mode;
      told?.(mode);
    },
    watched: () => told !== null,
  };
}
async function openWith(top, answers = {}) {
  const fake = fakeApi({ profile: profile(), ...answers });
  const screen = mount(root, { api: fake.api, useTheme: () => {}, ...top });
  await settle();
  return { ...fake, screen };
}

test("the theme shown is the one the button at the top chose", async () => {
  await openWith(topButton("dark"));
  assert.equal(field(root, "Theme").value, "dark");
});

test("pressing the button at the top shows here at once, and is not an unsaved change", async () => {
  const top = topButton();
  const { screen } = await openWith(top);
  assert.equal(field(root, "Theme").value, "system");
  top.press("dark");
  assert.equal(field(root, "Theme").value, "dark");
  assert.equal(screen.unsaved(), false);
  screen.destroy();
  assert.equal(top.watched(), false);
});

test("saving something else does not store the theme that was chosen for this browser only", async () => {
  const { calls } = await openWith(topButton("dark"), { saveProfile: profile({}, 8) });
  choose("How emails end", "Thanks,");
  await click(root, "Save preferences");
  assert.equal(calls.at(-1)[3].theme, "system");
});

test("the button at the top also wins over a theme picked here and not saved", async () => {
  const top = topButton();
  await openWith(top);
  await choose("Theme", "light");
  top.press("dark");
  assert.equal(field(root, "Theme").value, "dark");
});
