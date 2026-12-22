import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mountFacts } from "../../src/app/facts.js";
import { fakeApi, Problem } from "../support/data.js";
import { all, button, click, field, installDom, settle, text, type } from "../support/dom.js";

const FACTS = {
  employers: [{ name: "Oakmoss Labs", title: "Intern", bullets: ["Built a tool", "Fixed a bug"] }],
  schools: [],
  tools: ["Python", "SQL"],
  projects: [],
};
let root;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
});

test("shows what is saved and saves what is changed", async () => {
  const { api, calls } = fakeApi({ facts: { facts: FACTS }, saveFacts: { facts: FACTS } });
  mountFacts(root, { api });
  await settle();
  assert.equal(field(root, "Employer").value, "Oakmoss Labs");
  assert.equal(field(root, "What you did").value, "Built a tool\nFixed a bug");
  await type(field(root, "Tools and languages"), "Python, SQL\nGo, ");
  await click(root, "Add a school");
  await type(field(root, "School"), "Fernhill College");
  await click(root, "Save facts");
  const sent = calls.at(-1)[1];
  assert.deepEqual(sent.tools, ["Python", "SQL", "Go"]);
  assert.equal(sent.schools[0].name, "Fernhill College");
  assert.deepEqual(sent.employers[0].bullets, ["Built a tool", "Fixed a bug"]);
  assert.match(text(root), /Facts saved/);
});

test("starts empty with somewhere to begin", async () => {
  const { api } = fakeApi({ facts: { facts: null } });
  mountFacts(root, { api });
  await settle();
  assert.match(text(root), /Drafts use only what you enter here/);
  button(root, "Add an employer");
  button(root, "Add a project");
});

test("an item can be removed", async () => {
  const { api, calls } = fakeApi({ facts: { facts: FACTS }, saveFacts: { facts: FACTS } });
  mountFacts(root, { api });
  await settle();
  await click(root, "Remove Oakmoss Labs");
  await click(root, "Save facts");
  assert.deepEqual(calls.at(-1)[1].employers, []);
});

test("a refused save points at the field and keeps the text", async () => {
  const problem = new Problem("Some items need a name.", {
    fields: { "schools.0.name": "Enter a name" },
  });
  const { api } = fakeApi({ facts: { facts: FACTS }, saveFacts: problem });
  const handle = mountFacts(root, { api });
  await settle();
  await click(root, "Add a school");
  await type(field(root, "Degree"), "BSc");
  await click(root, "Save facts");
  const input = field(root, "School");
  assert.equal(input.getAttribute("aria-invalid"), "true");
  assert.match(text(root), /Enter a name/);
  assert.equal(field(root, "Degree").value, "BSc");
  assert.equal(handle.unsaved(), true);
});

test("a failed load offers another try and never an empty form", async () => {
  let up = false;
  const { api } = fakeApi({
    facts: () => {
      if (!up) throw new Problem("Medici is not running.");
      return { facts: FACTS };
    },
  });
  mountFacts(root, { api });
  await settle();
  assert.match(text(root), /Medici is not running/);
  assert.equal(all(root, "input").length, 0);
  up = true;
  await click(root, "Try again");
  assert.equal(field(root, "Employer").value, "Oakmoss Labs");
});

test("your name and contact details are shown, saved, and pointed at when wrong", async () => {
  const saved = { ...FACTS, contact: { name: "Wren Talbot-Ashe", links: ["https://example.test/wren"] } };
  const problem = new Problem("Some contact details need fixing.", {
    fields: { "contact.email": "Enter an address like name@example.com" },
  });
  const { api, calls } = fakeApi({ facts: { facts: saved }, saveFacts: problem });
  mountFacts(root, { api });
  await settle();
  assert.equal(field(root, "Your name").value, "Wren Talbot-Ashe");
  assert.equal(field(root, "Links").value, "https://example.test/wren");
  assert.match(text(root), /never sent to a model/);
  await type(field(root, "Email"), "nope");
  await click(root, "Save facts");
  assert.deepEqual(calls.at(-1)[1].contact, {
    name: "Wren Talbot-Ashe",
    email: "nope",
    phone: "",
    links: ["https://example.test/wren"],
  });
  assert.equal(field(root, "Email").getAttribute("aria-invalid"), "true");
  assert.match(text(root), /Enter an address like name@example.com/);
});
