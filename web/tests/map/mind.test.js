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
  assert.ok(all(root, "svg").length >= 3);
});

test("legend and branches use icons beside their words", () => {
  mountMindMap(root, {
    listing: { company: "Brightloom Analytics" },
    people: [{ id: 1, name: "Marisol Fennimore", label: "recruiter" }],
  });
  assert.ok(all(root, "svg").length >= 2);
  assert.match(text(root), /From the people found above/);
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
  assert.match(text(root), /Team members Rafi Castellane .*Greta Moorhollow/);
});

test("every person on the map shows confidence, company confirmation, the excerpt and its source", () => {
  mountMindMap(root, {
    listing: { company: "Brightloom Analytics" },
    people: [
      {
        id: 1,
        name: "Marisol Fennimore",
        label: "recruiter",
        confidence: "low",
        company_confirmed: false,
        excerpt: "Marisol Fennimore, talent partner at Brightloom",
        source_url: "https://search.example.test/result",
      },
    ],
  });
  const words = text(root);
  assert.match(words, /Low confidence/);
  assert.match(words, /Not confirmed by the company/);
  assert.match(words, /Marisol Fennimore, talent partner at Brightloom/);
  const source = all(root, "a").find((el) => text(el).includes("Source: search.example.test"));
  assert.equal(source.getAttribute("href"), "https://search.example.test/result");
});
