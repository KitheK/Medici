import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { createApi } from "../../src/app/api.js";
import { mountListing } from "../../src/review/review.js";
import { detail, fakeApi, NOW } from "../support/data.js";
import { all, installDom, settle } from "../support/dom.js";

let root;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
});

test("the review screen's footer links the privacy notice and the opt-out page", async () => {
  const { api } = fakeApi({ listing: detail() });
  mountListing(root, {
    api,
    id: 1,
    now: () => NOW,
    loadEditor: async () => () => ({ flush: async () => {}, destroy() {} }),
  });
  await settle();
  const footers = all(root, "footer");
  assert.equal(footers.length, 1);
  const links = all(footers[0], "a").map((a) => a.getAttribute("href"));
  assert.deepEqual(links, ["#/privacy", "#/opt-out"]);
});

test("recording an opt-out posts the identifier and company once", async () => {
  const sent = [];
  const api = createApi(async (path, options) => {
    sent.push([path, options.method, JSON.parse(options.body)]);
    return { ok: true, json: async () => ({ recorded: true }) };
  });
  await api.recordOptOut("morgan.vale@quillfeather.example.test", "");
  await api.recordOptOut("Morgan Vale", "Quillfeather Labs");
  assert.deepEqual(sent, [
    ["/api/opt-out", "POST", { identifier: "morgan.vale@quillfeather.example.test", company: null }],
    ["/api/opt-out", "POST", { identifier: "Morgan Vale", company: "Quillfeather Labs" }],
  ]);
});
