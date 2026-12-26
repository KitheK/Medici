import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mount } from "../../../src/profile/keys.js";
import { jumpTo, takeTarget, toProfile } from "../../../src/profile/link.js";
import { fakeApi, Problem } from "../../support/data.js";
import { all, button, click, field, fire, installDom, settle, text, type } from "../../support/dom.js";
import { providers } from "./providers.js";

const key = (name, state = "not_set") => ({ name, state, from: state === "set" ? "medici" : null });
const ALL = ["anthropic", "openai", "gemini", "logos", "opt_outs"];

let root;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
});

/** The page, with these keys set and this choice. Saving a choice answers like the server. */
async function open({ set = [], answers = {}, context = {}, ...choice } = {}) {
  const held = { set: new Set(set), choice };
  const now = () =>
    providers({ keys: Object.fromEntries([...held.set].map((name) => [name, "set"])), ...held.choice });
  const fake = fakeApi({
    keys: () => ({ keys: ALL.map((name) => key(name, held.set.has(name) ? "set" : "not_set")) }),
    providers: now,
    saveProviders: (writing, search, agreed) => {
      held.choice = { writing, search, agreed: [...(held.choice.agreed ?? []), ...agreed] };
      return now();
    },
    saveKey: (name) => (held.set.add(name), { key: key(name, "set") }),
    deleteKey: (name) => (held.set.delete(name), { key: key(name) }),
    ...answers,
  });
  const screen = mount(root, { api: fake.api, ...context });
  await settle();
  const saves = () => fake.calls.filter(([name]) => name === "saveProviders").map(([, ...sent]) => sent);
  return { ...fake, screen, saves };
}

const part = (title) =>
  all(root, "section").find((el) => all(el, "h2").some((heading) => text(heading) === title));
const service = () => part("Which AI service Medici uses");
const writing = () => field(service(), "For writing and reading");
const search = () => field(service(), "For web search");
const options = (select) => all(select, "option").map(text);
async function pick(select, value) {
  select.value = value;
  await fire(select, "change");
}

test("the service comes first, with Gemini for writing only and the reason why", async () => {
  await open();
  assert.ok(all(root, "section")[0] === service());
  assert.deepEqual(options(writing()), ["Anthropic", "OpenAI", "Gemini"]);
  assert.deepEqual(options(search()), [
    "Anthropic",
    "OpenAI",
    "None: read the company's own site only",
  ]);
  assert.match(text(service()), /Google does not allow its search results to be kept/);
  assert.deepEqual([writing().value, search().value], ["anthropic", "anthropic"]);
});

test("each choice is saved on its own, and what is not saved yet is not lost in silence", async () => {
  const { saves, screen } = await open({ set: ["anthropic", "openai"] });
  await pick(writing(), "openai");
  assert.equal(screen.unsaved(), true);
  assert.deepEqual(saves(), []);
  await click(service(), "Save choice");
  assert.deepEqual(saves(), [["openai", "anthropic", []]]);
  assert.equal(screen.unsaved(), false);
  assert.match(text(service()), /Saved\. It is used from now on, with no restart/);
  assert.match(text(part("OpenAI key")), /Used for writing and reading/);
  assert.match(text(part("Anthropic key")), /Used for web search/);
  assert.doesNotMatch(text(part("Anthropic key")), /Used for writing/);
  await pick(search(), "none");
  await click(service(), "Save choice");
  assert.deepEqual(saves().at(-1), ["openai", null, []]);
  assert.match(text(service()), /reads the company's own site only, so it finds nobody for a role/);
});

test("Gemini shows its note, and is not saved before the box is ticked", async () => {
  const { saves } = await open({ set: ["gemini"] });
  assert.doesNotMatch(text(service()), /billing/);
  await pick(writing(), "gemini");
  assert.match(text(service()), /Before you use Gemini People may read what you send/);
  const box = field(service(), "I have read this");
  await click(service(), "Save choice");
  assert.deepEqual(saves(), []);
  assert.match(text(service()), /Tick this first/);
  assert.ok(document.activeElement === box);
  box.checked = true;
  await click(service(), "Save choice");
  assert.deepEqual(saves(), [["gemini", "anthropic", ["gemini"]]]);
  assert.doesNotMatch(text(service()), /Before you use Gemini/);
});

test("changing one's mind takes the note away", async () => {
  await open();
  await pick(writing(), "gemini");
  await pick(writing(), "openai");
  assert.doesNotMatch(text(service()), /Before you use/);
});

test("a chosen service with no key is said plainly, with a way to its card", async () => {
  await open({ set: ["openai"], writing: "openai", search: "anthropic" });
  assert.match(
    text(service()),
    /Anthropic is chosen for web search, but it has no key\. Until it has one, finding people will not work/,
  );
  assert.doesNotMatch(text(service()), /OpenAI is chosen/);
  await click(service(), "Add the Anthropic key");
  assert.ok(document.activeElement === field(part("Anthropic key"), "Key"));
  await type(field(part("Anthropic key"), "Key"), "invented-key-0001");
  await click(part("Anthropic key"), "Add key");
  assert.doesNotMatch(text(service()), /has no key/);
  assert.match(text(part("Anthropic key")), /It works now/);
});

test("a key for a service that is not chosen says how to use it", async () => {
  await open({ set: ["anthropic"] });
  await type(field(part("OpenAI key"), "Key"), "invented-key-0002");
  await click(part("OpenAI key"), "Add key");
  assert.match(text(part("OpenAI key")), /To use it, choose OpenAI at the top/);
});

test("removing the key of a service in use says what stops working", async () => {
  await open({ set: ["anthropic", "openai"], writing: "openai", search: "openai" });
  await click(part("Anthropic key"), "Remove");
  assert.doesNotMatch(text(part("Anthropic key")), /will not work/);
  await click(part("OpenAI key"), "Remove");
  const stops = /finding people, writing emails and making resumes will not work/;
  assert.match(text(part("OpenAI key")), /for writing and reading and for web search\. Without it, /);
  assert.match(text(part("OpenAI key")), stops);
  await click(part("OpenAI key"), "Yes, remove");
  assert.match(text(part("OpenAI key")), /Key removed\. Until you add one or choose another service/);
  assert.match(text(service()), /OpenAI is chosen for writing and reading and for web search, but it has no key/);
});

test("a choice from the terminal is shown and locked", async () => {
  const { screen } = await open({ set: ["openai"], writing: "openai", search: null, from: "terminal" });
  assert.equal(all(service(), "select").length, 0);
  assert.deepEqual(all(service(), "button"), []);
  assert.match(text(service()), /Set in the terminal/);
  assert.match(text(service()), /For writing and reading: OpenAI/);
  assert.match(text(service()), /For web search: None: read/);
  assert.match(text(service()), /MEDICI_MODEL_PROVIDER/);
  assert.equal(screen.unsaved(), false);
});

test("a name from the terminal that Medici does not know, or a local model, is explained", async () => {
  await open({ writing: "local", search: "unknown", from: "terminal" });
  assert.match(text(service()), /A model on this computer/);
  assert.match(text(service()), /name Medici does not know/);
});

test("Gemini set in the terminal can still be agreed to", async () => {
  const { saves } = await open({ set: ["gemini"], writing: "gemini", search: null, from: "terminal" });
  field(service(), "I have read this").checked = true;
  await click(service(), "Accept");
  assert.deepEqual(saves(), [["gemini", null, ["gemini"]]]);
});

test("a choice that was not saved stays as it was picked", async () => {
  const { screen } = await open({
    answers: { saveProviders: new Problem("Medici could not use its settings folder.") },
  });
  await pick(writing(), "openai");
  await click(service(), "Save choice");
  assert.match(text(service()), /Not saved\. Medici could not use its settings folder/);
  assert.equal(writing().value, "openai");
  assert.equal(screen.unsaved(), true);
});

test("a link for a missing key opens its card, once", async () => {
  const link = toProfile({ code: "not_set_up", fields: { openai: "Add your OpenAI key" } });
  await fire(button(link, "Open Keys"), "click");
  await open({ context: { field: takeTarget("keys") } });
  assert.ok(document.activeElement === field(part("OpenAI key"), "Key"));
  assert.equal(takeTarget("keys"), undefined);

  await fire(button(toProfile({ code: "no_web_search" }), "Open Keys"), "click");
  await open({ context: { field: takeTarget("keys") } });
  assert.ok(document.activeElement === search());
});

test("a link opened in a new tab moves nothing here", async () => {
  jumpTo(null);
  const link = toProfile({ code: "key_needed", fields: { opt_outs: "Create the opt-out key" } });
  await fire(button(link, "Open Keys"), "click", { ctrlKey: true });
  assert.equal(takeTarget("keys"), undefined);
  assert.equal(toProfile({ code: "failed" }), null);
});
