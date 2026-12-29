import assert from "node:assert/strict";
import { test } from "node:test";

import { createApi } from "../../src/app/api.js";

const reply = (status, data) => ({
  ok: status < 400,
  status,
  json: async () => data,
  blob: async () => "blob",
});

function recorder(answer) {
  const calls = [];
  const api = createApi(async (path, options) => {
    calls.push({ path, ...options });
    if (answer instanceof Error) throw answer;
    return answer;
  });
  return { api, calls };
}

test("writes are JSON to the agreed addresses", async () => {
  const { api, calls } = recorder(reply(200, {}));
  await api.markGuess(4, "wrong");
  await api.optOut(4);
  await api.saveDraft(2, "resume", { skills: [] });
  await api.createDraft(2, "email", { person_id: 4 });
  assert.deepEqual(
    calls.map((call) => [call.method, call.path, call.body]),
    [
      ["POST", "/api/people/4/guess", '{"status":"wrong"}'],
      ["POST", "/api/people/4/opt-out", "{}"],
      ["PUT", "/api/listings/2/drafts/resume", '{"skills":[]}'],
      ["POST", "/api/listings/2/drafts/email", '{"person_id":4}'],
    ],
  );
  assert.ok(calls.every((call) => call.headers["Content-Type"] === "application/json"));
});

test("the saved list is written only through its own addresses", async () => {
  const { api, calls } = recorder(reply(200, {}));
  await api.savePerson(4);
  await api.saved();
  await api.exportSaved();
  await api.deleteSaved(9);
  await api.deleteAllSaved();
  assert.deepEqual(
    calls.map((call) => [call.method, call.path]),
    [
      ["POST", "/api/people/4/save"],
      ["GET", "/api/saved"],
      ["GET", "/api/saved/export"],
      ["POST", "/api/saved/9/delete"],
      ["POST", "/api/saved/delete-all"],
    ],
  );
});

test("a refusal carries the server's message, code and fields", async () => {
  const error = {
    code: "invalid",
    message: "A few details are missing.",
    fields: { url: "Enter" },
    problems: ["one reason"],
  };
  const { api } = recorder(reply(422, { error }));
  await assert.rejects(api.addListing({}), (problem) => {
    assert.equal(problem.message, error.message);
    assert.equal(problem.code, "invalid");
    assert.deepEqual(problem.fields, error.fields);
    assert.deepEqual(problem.problems, ["one reason"]);
    return true;
  });
});

test("a stopped server is explained", async () => {
  const { api } = recorder(new TypeError("Failed to fetch"));
  await assert.rejects(api.listings(), { code: "offline", message: /Medici is not running/ });
});

test("the PDF comes back as a file", async () => {
  const { api, calls } = recorder(reply(200));
  assert.equal(await api.resumePdf(3), "blob");
  assert.equal(calls[0].path, "/api/listings/3/resume.pdf");
});

test("keys, the profile and your data use the agreed addresses", async () => {
  const { api, calls } = recorder(reply(200, {}));
  await api.keys();
  await api.saveKey("openai", "invented");
  await api.testKey("openai");
  await api.createKey("opt_outs");
  await api.deleteKey("openai");
  await api.profile();
  await api.saveProfile("education", 7, []);
  await api.suggestProfile("Oakmoss Labs", "Wren");
  await api.suggestProfile("Oakmoss Labs", "Wren", { send: true });
  await api.profilePdf();
  await api.dataSummary();
  await api.exportData();
  await api.deleteData("facts");
  assert.deepEqual(
    calls.map((call) => [call.method, call.path, call.body]),
    [
      ["GET", "/api/keys", undefined],
      ["PUT", "/api/keys/openai", '{"value":"invented"}'],
      ["POST", "/api/keys/openai/test", "{}"],
      ["POST", "/api/keys/opt_outs/create", "{}"],
      ["POST", "/api/keys/openai/delete", "{}"],
      ["GET", "/api/profile", undefined],
      ["PUT", "/api/profile/education", '{"version":7,"value":[]}'],
      ["POST", "/api/profile/suggest", '{"text":"Oakmoss Labs","name":"Wren","send":false}'],
      ["POST", "/api/profile/suggest", '{"text":"Oakmoss Labs","name":"Wren","send":true}'],
      ["GET", "/api/profile/preview.pdf", undefined],
      ["GET", "/api/data", undefined],
      ["GET", "/api/data/export", undefined],
      ["POST", "/api/data/delete", '{"what":"facts"}'],
    ],
  );
});

test("the choice of service has one address, and null means no web search", async () => {
  const { api, calls } = recorder(reply(200, {}));
  await api.providers();
  await api.saveProviders("gemini", null, ["gemini"]);
  assert.deepEqual(
    calls.map((call) => [call.method, call.path, call.body]),
    [
      ["GET", "/api/providers", undefined],
      ["PUT", "/api/providers", '{"writing":"gemini","search":null,"agreed":["gemini"]}'],
    ],
  );
});

test("what fits a role is read from the role's own address", async () => {
  const { api, calls } = recorder(reply(200, {}));
  await api.fit(7);
  assert.deepEqual([calls[0].method, calls[0].path], ["GET", "/api/listings/7/fit"]);
});

test("a resume file is sent as bytes, without its name", async () => {
  const { api, calls } = recorder(reply(200, { text: "a" }));
  const bytes = new ArrayBuffer(3);
  assert.deepEqual(await api.readResume(bytes), { text: "a" });
  assert.deepEqual(calls, [
    {
      path: "/api/profile/read-file",
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: bytes,
    },
  ]);
});
