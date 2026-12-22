import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mountMindMap } from "../../src/map/index.js";
import { all, installDom, text } from "../support/dom.js";

let root;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
});

test("shows the company, then the recruiter and the team, in full", () => {
  mountMindMap(root, {
    listing: { company: "Brightloom Analytics" },
    people: [
      { id: 1, name: "Marisol Fennimore", label: "recruiter", role_text: "Talent partner" },
      { id: 2, name: "Ines Okonjo-Hale", label: "team", role_text: "Data engineer" },
    ],
  });
  const words = text(root);
  assert.match(words, /Brightloom Analytics Suspected recruiter Marisol Fennimore Talent partner/);
  assert.match(words, /Team member Ines Okonjo-Hale Data engineer/);
  assert.equal(all(root, "svg").length, 0);
});

test("a role with only team members has no recruiter branch", () => {
  mountMindMap(root, {
    listing: { company: "Saltmarsh Health" },
    people: [
      { id: 3, name: "Rafi Castellane", label: "team" },
      { id: 4, name: "Greta Moorhollow", label: "team" },
    ],
  });
  assert.doesNotMatch(text(root), /recruiter/);
  assert.match(text(root), /Team members Rafi Castellane Greta Moorhollow/);
});
