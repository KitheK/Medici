import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { mountProfile } from "../../../src/profile/index.js";
import { mount } from "../../../src/profile/overview.js";
import { Problem } from "../../support/data.js";
import { all, button, click, field, fire, installDom, settle, text } from "../../support/dom.js";
import { profile, server } from "./fake.js";

let root;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
});
const open = async (fake = server(), context = {}) => {
  const screen = mount(root, { api: fake.api, sections: ["about", "projects"], ...context });
  await settle();
  return screen;
};

test("it lists what is missing with links, and says what is ready", async () => {
  await open();
  const rows = all(root, (el) => el.getAttribute("class") === "ready-row").map(text);
  assert.match(rows[0], /Finding people 1 thing missing Add your Anthropic key/);
  assert.match(rows[1], /Writing emails Ready/);
  assert.match(rows[2], /Making a resume 2 things missing/);
  assert.equal(button(root, "Add your phone").getAttribute("href"), "#/profile/about");
  assert.throws(() => button(root, "Add your Anthropic key")); // the keys cannot be opened here
});

test("it counts, and never gives a percentage", async () => {
  await open();
  const cards = all(root, (el) => el.getAttribute("class") === "stat-card").map(text);
  assert.deepEqual(cards, ["1 School", "3 Jobs", "1 Project", "3 Skills and tools"]);
  assert.doesNotMatch(text(root), /%|percent/);
});

test("the preview shows the PDF and lets it go on leaving", async () => {
  const gone = [];
  const screen = await open(server(profile(), { profilePdf: "pdf" }), {
    createUrl: () => "blob:one",
    revokeUrl: (url) => gone.push(url),
  });
  await click(root, "Preview my resume");
  assert.equal(all(root, "iframe")[0].getAttribute("src"), "blob:one");
  screen.destroy();
  assert.deepEqual(gone, ["blob:one"]);
});

test("without a preview it shows what the server said", async () => {
  await open(server(profile(), { profilePdf: new Problem("The preview is not available yet.") }));
  await click(root, "Preview my resume");
  assert.match(text(root), /The preview is not available yet\./);
  assert.equal(all(root, "iframe").length, 0);
});

test("the profile opens on the overview, and a link there leads to the field", async () => {
  const { api } = server();
  mountProfile(root, { api });
  await settle();
  assert.equal(text(all(root, "h1")[0]), "Your profile");
  const links = all(all(root, "nav")[0], "a").map(text);
  assert.deepEqual(links.slice(0, 6), ["Overview", "About you", "Education", "Experience", "Projects", "Skills"]);
  await click(root, "Add your phone");
  mountProfile(root, { api, name: "about" });
  await settle();
  assert.equal(document.activeElement, field(root, "Phone"));
  // Only once: opening the section again begins at its heading.
  document.activeElement = null;
  mountProfile(root, { api, name: "about" });
  await settle();
  assert.equal(document.activeElement, null);
});

test("the phone menu opens and closes, also with Escape", async () => {
  mountProfile(root, { api: server().api, name: "skills" });
  await settle();
  const toggle = button(root, "Section: Skills");
  const state = () => toggle.getAttribute("aria-expanded");
  await fire(toggle, "click");
  assert.equal(state(), "true");
  await fire(all(root, "nav")[0], "keydown", { key: "Escape" });
  assert.equal(state(), "false");
  assert.equal(document.activeElement, toggle);
});
