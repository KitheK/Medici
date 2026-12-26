import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mount, ready } from "../../../src/profile/keys.js";
import { fakeApi, Problem } from "../../support/data.js";
import { all, button, click, field, installDom, settle, text, type } from "../../support/dom.js";
import { providers } from "./providers.js";

const SECRET = "sk-invented-key-for-tests-only";
const key = (name, state = "not_set", from = null) => ({ name, state, from });
const NONE = [key("anthropic"), key("logos"), key("opt_outs")];
const HERE = key("anthropic", "set", "medici");

let root;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
});

async function open(keys, answers = {}, context = {}) {
  const fake = fakeApi({ keys: { keys }, providers: providers(), ...answers });
  const screen = mount(root, { api: fake.api, ...context });
  await settle();
  return { ...fake, screen };
}
const card = (title) =>
  all(root, "section").find((el) => all(el, "h2").some((heading) => text(heading) === title));
const anthropic = () => card("Anthropic key");
const logos = () => card("Logo.dev secret key");
const optOuts = () => card("Opt-out key");
const buttons = (el) => all(el, "button").map(text);
/** Everything the page holds: words, attributes and what is in its fields. */
const everything = (el = root) =>
  JSON.stringify([
    text(el),
    all(el, () => true).map((node) => [node.value, [...node.attributes.values()]]),
  ]);

test("the section is in the menu", () => assert.equal(ready, true));

test("every state is said in words", async () => {
  await open(NONE);
  for (const box of [anthropic(), logos(), optOuts()]) assert.match(text(box), /Not set/);

  await open([HERE, key("logos", "set", "terminal"), key("opt_outs", "lost")]);
  assert.match(text(anthropic()), /Set here/);
  assert.match(text(logos()), /Set in the terminal/);
  assert.match(text(optOuts()), /Lost/);
  assert.match(text(optOuts()), /Put the old key back/);
});

test("a refused key is said beside its state, until the key changes", async () => {
  await open([HERE, ...NONE.slice(1)], {
    testKey: { result: "refused" },
    saveKey: { key: HERE },
  });
  await click(anthropic(), "Test");
  assert.match(text(anthropic()), /Set here/);
  assert.match(text(anthropic()), /Refused at the last test/);
  await click(anthropic(), "Replace");
  await type(field(anthropic(), "New key"), SECRET);
  await click(anthropic(), "Save key");
  assert.doesNotMatch(text(anthropic()), /Refused/);
});

test("accepted and unreachable are different answers", async () => {
  const results = ["accepted", "unreachable"];
  await open([HERE, ...NONE.slice(1)], { testKey: () => ({ result: results.shift() }) });
  await click(anthropic(), "Test");
  assert.match(text(anthropic()), /Accepted at the last test/);
  await click(anthropic(), "Test");
  assert.match(text(anthropic()), /could not reach/i);
  assert.doesNotMatch(text(anthropic()), /Accepted|Refused/);
});

test("privacy: a saved key leaves the page and is never put in the browser's storage", async () => {
  const kept = [];
  const store = { setItem: (...args) => kept.push(args), getItem: () => null };
  const before = ["localStorage", "sessionStorage"].map((name) => [
    name,
    Object.getOwnPropertyDescriptor(globalThis, name),
  ]);
  for (const [name] of before) {
    Object.defineProperty(globalThis, name, { value: store, configurable: true });
  }
  try {
    const { calls } = await open(NONE, { saveKey: { key: HERE } });
    const input = field(anthropic(), "Key");
    assert.equal(input.getAttribute("type"), "password");
    assert.equal(input.getAttribute("autocomplete"), "off");
    await type(input, `  ${SECRET} `);
    await click(anthropic(), "Add key");
    assert.deepEqual(calls.at(-1), ["saveKey", "anthropic", SECRET]);
    assert.equal(input.value, "");
    assert.ok(!everything().includes(SECRET));
    assert.match(text(anthropic()), /Set here/);
    assert.deepEqual(kept, []);
  } finally {
    for (const [name, was] of before) {
      if (was) Object.defineProperty(globalThis, name, was);
      else delete globalThis[name];
    }
  }
});

test("privacy: leaving the page clears a key that was typed but not saved", async () => {
  const { screen } = await open(NONE);
  const input = field(anthropic(), "Key");
  assert.equal(screen.unsaved(), false);
  await type(input, SECRET);
  assert.equal(screen.unsaved(), true);
  screen.destroy();
  assert.equal(input.value, "");
});

test("privacy: cancelling a replacement clears it, and changes nothing", async () => {
  const { screen, calls } = await open([HERE, ...NONE.slice(1)]);
  await click(anthropic(), "Replace");
  const input = field(anthropic(), "New key");
  await type(input, SECRET);
  await click(anthropic(), "Cancel");
  assert.equal(input.value, "");
  assert.equal(screen.unsaved(), false);
  assert.deepEqual(calls, [["keys"], ["providers"]]);
});

test("privacy: a refused save says why beside the field, without the key", async () => {
  const message = "This does not look like a key. Copy it again, with nothing before or after.";
  const { screen } = await open(NONE, {
    saveKey: new Problem(message, { code: "invalid", fields: { value: message } }),
  });
  const input = field(anthropic(), "Key");
  await type(input, SECRET);
  await click(anthropic(), "Add key");
  assert.equal(input.getAttribute("aria-invalid"), "true");
  assert.equal(text(root).split(message).length, 2, "said once");
  assert.ok(!text(root).includes(SECRET));
  assert.equal(screen.unsaved(), true);
});

test("an answer that arrives after leaving changes nothing", async () => {
  let answer;
  const { screen } = await open(NONE, {
    saveKey: () => new Promise((resolve) => (answer = resolve)),
  });
  const input = field(anthropic(), "Key");
  await type(input, SECRET);
  await click(anthropic(), "Add key");
  screen.destroy();
  answer({ key: HERE });
  await settle();
  assert.equal(input.value, "");
  assert.ok(!everything().includes(SECRET));
});

test("an empty field or Logo.dev's publishable key is caught before anything is sent", async () => {
  const { calls } = await open(NONE);
  await click(anthropic(), "Add key");
  assert.match(text(anthropic()), /Paste the key first/);
  await type(field(logos(), "Key"), "pk_invented_publishable");
  await click(logos(), "Add key");
  assert.match(text(logos()), /publishable key/);
  assert.deepEqual(calls, [["keys"], ["providers"]]);
});

test("a second click while saving does not save twice", async () => {
  let answer;
  const { calls } = await open(NONE, {
    saveKey: () => new Promise((resolve) => (answer = resolve)),
  });
  await type(field(anthropic(), "Key"), SECRET);
  await click(anthropic(), "Add key");
  await click(anthropic(), "Add key");
  answer({ key: HERE });
  await settle();
  assert.equal(calls.filter(([name]) => name === "saveKey").length, 1);
});

test("removing asks first, and leaves a key typed in another card alone", async () => {
  const { calls } = await open([HERE, ...NONE.slice(1)], {
    deleteKey: { key: key("anthropic") },
  });
  const other = field(logos(), "Key");
  await type(other, "sk_invented_logo");
  await click(anthropic(), "Remove");
  assert.deepEqual(calls, [["keys"], ["providers"]]);
  await click(anthropic(), "Yes, remove");
  assert.deepEqual(calls.at(-1), ["deleteKey", "anthropic"]);
  assert.match(text(anthropic()), /Not set/);
  assert.match(text(anthropic()), /Key removed/);
  assert.equal(field(logos(), "Key").value, "sk_invented_logo");
});

test("a key set in the terminal can be tested, and the page says where to change it", async () => {
  await open([key("anthropic", "set", "terminal"), ...NONE.slice(1)]);
  assert.deepEqual(buttons(anthropic()), ["Test"]);
  assert.match(text(anthropic()), /ANTHROPIC_API_KEY/);
});

test("the opt-out key can only be created, once, and never when it is lost", async () => {
  const made = key("opt_outs", "set", "medici");
  const { calls } = await open(NONE, { createKey: { key: made } });
  assert.deepEqual(buttons(optOuts()), ["Create key"]);
  assert.equal(all(optOuts(), "input").length, 0);
  await click(optOuts(), "Create key");
  assert.deepEqual(calls.at(-1), ["createKey", "opt_outs"]);
  assert.match(text(optOuts()), /Set here/);
  assert.deepEqual(buttons(optOuts()), []);

  await open([...NONE.slice(0, 2), key("opt_outs", "lost")]);
  assert.deepEqual(buttons(optOuts()), []);
});

test("an opt-out key the terminal holds but Medici cannot use is explained", async () => {
  await open([...NONE.slice(0, 2), key("opt_outs", "not_set", "terminal")]);
  assert.match(text(optOuts()), /Not set/);
  assert.match(text(optOuts()), /terminal holds .* cannot use/);
  assert.match(text(optOuts()), /at least 32/);
  assert.deepEqual(buttons(optOuts()), []);
});

test("when the state changed elsewhere, the card shows what is true now", async () => {
  const states = [NONE, [...NONE.slice(0, 2), key("opt_outs", "lost")]];
  await open(NONE, {
    keys: () => ({ keys: states.shift() }),
    createKey: new Problem("A new key would forget them, so none was made.", { code: "lost" }),
  });
  await click(optOuts(), "Create key");
  assert.match(text(optOuts()), /Lost/);
  assert.match(text(optOuts()), /none was made/);
  assert.deepEqual(buttons(optOuts()), []);
});

test("a save that failed keeps the field, so it can be tried again", async () => {
  await open(NONE, {
    saveKey: new Problem("Medici could not use its key folder, so nothing was changed.", {
      code: "not_saved",
    }),
  });
  await type(field(anthropic(), "Key"), SECRET);
  await click(anthropic(), "Add key");
  assert.match(text(anthropic()), /nothing was changed/);
  assert.equal(field(anthropic(), "Key").value, SECRET);
});

test("each card says what works without the key, and where to get one", async () => {
  await open(NONE);
  assert.match(text(anthropic()), /Without it/);
  assert.match(text(logos()), /Without it/);
  assert.match(text(logos()), /free plan/);
  assert.match(text(logos()), /sk_/);
  assert.match(text(optOuts()), /Without it/);
  const links = all(root, "a").map((a) => a.getAttribute("href"));
  assert.ok(links.some((href) => href.startsWith("https://platform.claude.com/")));
  assert.ok(links.some((href) => href.startsWith("https://www.logo.dev")));
  await open([key("openai"), key("gemini")]);
  assert.match(text(card("OpenAI key")), /Without it.*You pay OpenAI/);
  assert.match(text(card("Gemini key")), /does not search the web.*Without it.*billing on/);
  const more = all(root, "a").map((a) => a.getAttribute("href"));
  assert.deepEqual(more, ["https://platform.openai.com/api-keys", "https://aistudio.google.com/api-keys"]);
});

test("keys that cannot be listed can be asked for again", async () => {
  await open([], { keys: new Problem("Medici is not running.", { code: "offline" }) });
  assert.ok(button(root, "Try again"));
});
