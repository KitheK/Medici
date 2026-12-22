import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mountMindMap } from "../../src/map/index.js";
import { installDom, text } from "../support/dom.js";

let root;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
});

test("renders company, recruiter and team from payload", () => {
  mountMindMap(root, {
    listing: { company: "Brightloom Analytics" },
    people: [
      { id: 1, name: "Marisol Fennimore", label: "recruiter" },
      { id: 2, name: "Ines Okonjo-Hale", label: "team" },
    ],
  });
  assert.match(text(root), /Brightloom An/);
  assert.match(text(root), /Marisol Fenni/);
  assert.match(text(root), /Ines Okonjo/);
});