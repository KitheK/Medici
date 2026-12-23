import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { applyDecisions, approvalScreen, changedBullets } from "../../src/resume/approval.js";
import { all, button, click, installDom, text } from "../support/dom.js";

// Invented facts and an invented draft written from them.
const FACTS = {
  employers: [
    { name: "Oakmoss Labs", title: "Intern", bullets: ["Built a tool to sort invoices", "Fixed bugs in the billing page"] },
  ],
  schools: [],
  tools: ["Python"],
  projects: [{ name: "Tidewatch", tools: ["Python"], bullets: ["Wrote a tide table reader"] }],
};
const DRAFT = {
  education: [],
  experience: [
    {
      employer: "Oakmoss Labs",
      title: "Intern",
      dates: "2025",
      location: "",
      bullets: ["Fixed bugs in the billing page", "Built a Python tool that sorts invoices"],
    },
  ],
  projects: [
    { name: "Tidewatch", dates: "", tools: ["Python"], bullets: ["Wrote a tide table reader", "Led a team of five"] },
  ],
  skills: ["Python"],
};

let root;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
});

test("only reworded bullets are changes, each paired with the bullet it came from", () => {
  const changes = changedBullets(FACTS, DRAFT);
  assert.deepEqual(
    changes.map(({ section, entry, bullet, original, draft }) => [section, entry, bullet, original, draft]),
    [
      ["experience", 0, 1, "Built a tool to sort invoices", "Built a Python tool that sorts invoices"],
      ["projects", 0, 1, null, "Led a team of five"],
    ],
  );
  assert.equal(changes[0].where, "Experience: Oakmoss Labs");
});

test("an entry not in your facts makes every bullet a change with nothing to go back to", () => {
  const draft = { ...DRAFT, experience: [{ ...DRAFT.experience[0], employer: "Elsewhere Co" }], projects: [] };
  const changes = changedBullets(FACTS, draft);
  assert.equal(changes.length, 2);
  assert.ok(changes.every((change) => change.original === null));
});

test("accepting keeps the draft, rejecting restores your words or leaves the bullet out", () => {
  const changes = changedBullets(FACTS, DRAFT);
  const out = applyDecisions(DRAFT, changes, ["reject", "reject"]);
  assert.deepEqual(out.experience[0].bullets, ["Fixed bugs in the billing page", "Built a tool to sort invoices"]);
  assert.deepEqual(out.projects[0].bullets, ["Wrote a tide table reader"]);
  const kept = applyDecisions(DRAFT, changes, ["accept", "accept"]);
  assert.deepEqual(kept, DRAFT);
  assert.deepEqual(DRAFT.projects[0].bullets.length, 2); // the draft passed in is not changed
});

test("applying with any bullet undecided is refused", () => {
  const changes = changedBullets(FACTS, DRAFT);
  assert.throws(() => applyDecisions(DRAFT, changes, ["accept", null]), /every changed bullet/);
});

test("the screen shows each change side by side and waits for every decision", async () => {
  let used = null;
  const screen = approvalScreen({ facts: FACTS, resume: DRAFT, onDone: (resume) => { used = resume; } });
  root.append(screen.el);

  const rows = all(root, (el) => el.tagName === "LI");
  assert.equal(rows.length, 2);
  assert.match(text(rows[0]), /Your facts Built a tool to sort invoices Draft Built a Python tool that sorts invoices/);
  assert.match(text(rows[1]), /Not in your facts\. Rejecting leaves it out\. Draft Led a team of five/);
  assert.match(text(root), /2 changed bullets still to decide/);
  assert.equal(button(root, "Use these bullets").disabled, true);

  await click(root, "Accept bullet 1");
  assert.equal(button(root, "Accept bullet 1").getAttribute("aria-pressed"), "true");
  assert.match(text(root), /1 changed bullet still to decide/);
  await assert.rejects(click(root, "Use these bullets"), /disabled/);
  assert.equal(used, null);

  await click(root, "Reject bullet 2");
  assert.match(text(rows[1]), /This bullet will be left out/);
  assert.equal(button(root, "Use these bullets").disabled, false);
  await click(root, "Use these bullets");
  assert.deepEqual(used.experience[0].bullets[1], "Built a Python tool that sorts invoices");
  assert.deepEqual(used.projects[0].bullets, ["Wrote a tide table reader"]);
});

test("a decision can be changed before it is used", async () => {
  let used = null;
  root.append(approvalScreen({ facts: FACTS, resume: DRAFT, onDone: (resume) => { used = resume; } }).el);
  await click(root, "Accept bullet 1");
  await click(root, "Reject bullet 1");
  assert.equal(button(root, "Accept bullet 1").getAttribute("aria-pressed"), "false");
  assert.equal(button(root, "Reject bullet 1").getAttribute("aria-pressed"), "true");
  await click(root, "Accept bullet 2");
  await click(root, "Use these bullets");
  assert.equal(used.experience[0].bullets[1], "Built a tool to sort invoices");
});
