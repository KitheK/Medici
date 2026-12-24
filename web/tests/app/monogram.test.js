// A company's letters, and its logo over them once there is one.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, mock, test } from "node:test";
import { all, installDom, text } from "../support/dom.js";

/** The browser's own watcher. `comeIntoView` stands for scrolling to a row. */
const watched = new Set();
let report;
globalThis.IntersectionObserver = class {
  constructor(callback) {
    report = callback;
  }
  observe(el) {
    watched.add(el);
  }
  unobserve(el) {
    watched.delete(el);
  }
};
const { companyMonogram, RETRY_AFTER } = await import("../../src/app/monogram.js");

let credit;
let asked;
let nextId = 1000;
const comeIntoView = (target) => {
  if (watched.has(target)) report([{ isIntersecting: true, target }]);
};
const answer = (kind, img = asked.at(-1)) => img.listeners.get(kind)[0]({ target: img });
function show(props = {}) {
  const logo = companyMonogram("Brightloom Analytics", { id: (nextId += 1), ...props });
  document.body.append(logo);
  return logo;
}

beforeEach(() => {
  mock.timers.enable({ apis: ["setTimeout", "Date"], now: 1_800_000_000_000 });
  watched.clear();
  asked = [];
  const document = installDom();
  const { createElement } = document;
  document.createElement = (tag) => {
    const el = createElement(tag);
    if (tag === "img") asked.push(el);
    return el;
  };
  credit = document.createElement("footer");
  credit.hidden = true;
  document.getElementById = (id) => (id === "logo-credit" ? credit : null);
  document.body.append(credit);
});
afterEach(() => mock.timers.reset());

test("the letters are there from the start, and a role with no id asks for nothing", () => {
  assert.equal(text(show()), "BA");
  const alone = show({ id: null });
  assert.equal(text(alone), "BA");
  assert.equal(watched.has(alone), false);
});

test("the logo is asked of Medici's own server, only once its row is in view", () => {
  const logo = show({ id: 7 });
  report([{ isIntersecting: false, target: logo }]);
  assert.equal(asked.length, 0);
  comeIntoView(logo);
  assert.equal(asked.length, 1);
  assert.equal(asked[0].getAttribute("src"), "/api/logos/7");
  assert.equal(asked[0].getAttribute("alt"), "");
});

test("the logo and the credit appear only once a logo has loaded", () => {
  const logo = show();
  comeIntoView(logo);
  assert.equal(all(logo, "img").length, 0);
  assert.equal(credit.hidden, true);
  answer("load");
  assert.equal(all(logo, "img").length, 1);
  assert.equal(credit.hidden, false);
  comeIntoView(show());
  answer("load");
  const links = all(credit, "a");
  assert.equal(links.length, 1);
  assert.equal(links[0].getAttribute("href"), "https://logo.dev");
  assert.match(links[0].getAttribute("rel"), /noopener/);
  assert.match(text(links[0]), /Logos provided by Logo\.dev/);
});

test("a missing logo leaves the letters, and is asked for again a few times, then left", () => {
  const logo = show();
  comeIntoView(logo);
  let count = 1;
  for (const seconds of RETRY_AFTER) {
    answer("error");
    assert.equal(text(logo), "BA");
    mock.timers.tick(seconds * 1000 - 1);
    comeIntoView(logo);
    assert.equal(asked.length, count);
    mock.timers.tick(1);
    comeIntoView(logo);
    count += 1;
    assert.equal(asked.length, count);
  }
  answer("error");
  mock.timers.tick(24 * 3600 * 1000);
  comeIntoView(logo);
  assert.equal(asked.length, count);
  assert.equal(all(logo, "img").length, 0);
});

test("drawing the list again does not ask again sooner, and a row that left asks no more", () => {
  const first = show();
  const id = nextId;
  comeIntoView(first);
  answer("error");
  first.remove();
  const second = show({ id });
  comeIntoView(second);
  assert.equal(asked.length, 1);
  mock.timers.tick(RETRY_AFTER[0] * 1000);
  assert.equal(watched.has(first), false);
  comeIntoView(second);
  assert.equal(asked.length, 2);
});

test("the page starts with the credit hidden", () => {
  const html = readFileSync(new URL("../../index.html", import.meta.url), "utf8");
  assert.match(html, /<footer[^>]*id="logo-credit"[^>]*\shidden/);
});
