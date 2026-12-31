import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mountPrivacy } from "../../src/legal/privacy.js";
import { all, installDom, text } from "../support/dom.js";

let root;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
});

test("the notice states the real rules: 14 days, removal everywhere, nothing sent", () => {
  mountPrivacy(root);
  const words = text(root);
  assert.match(words, /deleted 14 days after Medici adds it/);
  assert.match(words, /removed from every listing/);
  assert.match(words, /never sends an email, a message or a connection request/);
  assert.match(words, /only when you click Save/);
  assert.match(words, /deleted 180 days after their page was last checked/);
  // The 30 day rule is for unsaved contacts, which the app never stores.
  assert.doesNotMatch(words, /30 days/);
});

test("privacy sections pair icons with their headings", () => {
  mountPrivacy(root);
  assert.ok(all(root, "svg").length >= 5);
  assert.match(text(root), /What is kept, and for how long/);
  assert.match(text(root), /What Medici never does/);
});

test("the notice says plainly that it is a draft awaiting legal review", () => {
  mountPrivacy(root);
  assert.match(text(root), /Draft — awaiting legal review \(E0-2\)/);
});

test("the notice says what leaves this computer", () => {
  mountPrivacy(root);
  const words = text(root);
  assert.match(words, /public web pages/);
  assert.match(words, /robots\.txt/);
  assert.match(words, /Anthropic/);
  assert.match(words, /icon from that company's own site, once, or from the image server.*page on a job board.*nothing about you, a person or the role.*MEDICI_LOGOS to off/s);
  assert.match(words, /never contacts a mail server/);
});

test("each AI service is named with what it gets, keeps and trains on, and how to choose none", () => {
  mountPrivacy(root);
  const words = text(root);
  assert.match(words, /AI services you choose/);
  assert.match(words, /Without a key, nothing goes to any of them/);
  assert.match(words, /never moves to another service by itself/);
  assert.match(words, /never adds your name, email, phone, links or city to what it sends/);
  assert.match(words, /Anthropic:.*does not train.*without your permission/s);
  assert.match(words, /OpenAI:.*not to store.*up to a month.*does not train/s);
  assert.match(words, /Gemini:.*never searches the web.*free tier.*people may read it.*billing on/s);
});

test("the notice says what an AI app connected through MCP sees", () => {
  mountPrivacy(root);
  const words = text(root);
  assert.match(words, /AI app you connect/);
  assert.match(words, /sees what Medici's tools return.*names.*unverified email/s);
  assert.match(words, /passes it to its own provider/);
  assert.match(words, /never given a key/);
  assert.match(words, /your own name, email, phone and links are taken out/);
  assert.match(words, /Your city stays where a posting or a quote already names it, and nothing says that it is yours/);
  assert.match(words, /Nothing is connected until you set it up/);
});

test("the notice says where keys and logos are kept", () => {
  mountPrivacy(root);
  const words = text(root);
  assert.match(words, /keys you add stay in your account's own settings folder/);
  assert.match(words, /logo stays on this computer until you delete everything/);
});

test("the notice covers the profile: preferences, filling it in, download and deletion", () => {
  mountPrivacy(root);
  const words = text(root);
  assert.match(words, /preferences.*how your emails end.*theme/s);
  assert.match(words, /Your preferences never leave this computer/);
  assert.match(words, /takes out your name, email addresses, phone numbers and links.*shows you/s);
  assert.match(words, /Only after you agree.*go to the AI service you chose.*does not keep the text/s);
  assert.match(words, /city.*only at the top of the text and on lines with other contact details/);
  assert.match(words, /never holds a key/);
  assert.match(words, /Delete everything.*Opt-outs and their key stay/s);
  const links = all(root, "a").map((a) => a.getAttribute("href"));
  assert.ok(links.includes("#/profile/data") && links.includes("#/profile"));
  assert.doesNotMatch(words, /Your facts page/);
});

test("the notice says the opt-out list keeps keyed hashes, never the addresses", () => {
  mountPrivacy(root);
  const words = text(root);
  assert.match(words, /keyed hash/);
  assert.match(words, /not the name, company or email itself/);
});

test("the notice says that later job descriptions are checked too", () => {
  mountPrivacy(root);
  assert.match(text(root), /Every job description is checked against it when it is saved, and one that names the person is not kept/);
});

test("the notice says that the company's website may be looked for", () => {
  mountPrivacy(root);
  assert.match(text(root), /When you look for people, it may first read the company's page on a job board/);
});

test("the notice links to the opt-out page", () => {
  mountPrivacy(root);
  const links = all(root, (el) => el.tagName === "A").map((a) => a.getAttribute("href"));
  assert.ok(links.includes("#/opt-out"));
});
