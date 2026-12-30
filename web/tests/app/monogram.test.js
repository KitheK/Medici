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
const { companyMonogram, RETRY_AFTER, SMALLEST_SHOWN } = await import("../../src/app/monogram.js");

let images;
let asked;
let answers; // what Medici says, in turn; the last one again and again
let nextId = 1000;
const FOUND = { logo: "/api/logo?domain=brightloom.example", size: 180, looking: false };
const LOOKING = { logo: null, looking: true };
const NONE = { logo: null, looking: false };
const settle = async () => {
  for (let turn = 0; turn < 10; turn += 1) await Promise.resolve();
};
const comeIntoView = async (target) => {
  if (watched.has(target)) report([{ isIntersecting: true, target }]);
  await settle();
};
const loaded = (img = images.at(-1)) => img.listeners.get("load")[0]({ target: img });
function show(props = {}, company = "Brightloom Analytics") {
  const logo = companyMonogram(company, { id: (nextId += 1), ...props });
  document.body.append(logo);
  return logo;
}

beforeEach(() => {
  mock.timers.enable({ apis: ["setTimeout", "Date"], now: 1_800_000_000_000 });
  watched.clear();
  images = [];
  asked = [];
  answers = [FOUND];
  globalThis.fetch = async (address) => {
    asked.push(address);
    const answer = answers.length > 1 ? answers.shift() : answers[0];
    if (answer instanceof Error) throw answer;
    return { ok: true, json: async () => answer };
  };
  const document = installDom();
  const { createElement } = document;
  document.createElement = (tag) => {
    const el = createElement(tag);
    if (tag === "img") images.push(el);
    return el;
  };
});
afterEach(() => mock.timers.reset());

test("the letters are there from the start, and a role with no id asks for nothing", () => {
  assert.equal(text(show()), "BA");
  const alone = show({ id: null });
  assert.equal(text(alone), "BA");
  assert.equal(watched.has(alone), false);
});

test("a company has the same colour every time, and companies do not all share one", () => {
  const colour = (name) => show({ id: null }, name).getAttribute("data-colour");
  assert.equal(colour("Brightloom"), colour(" brightloom "));
  const names = ["Brightloom", "Oakmoss", "Fernhill", "Saltmarsh", "Pinegrove", "Tidewater", "Northquill"];
  assert.ok(new Set(names.map(colour)).size >= 3);
  const css = readFileSync(new URL("../../styles/logos.css", import.meta.url), "utf8");
  for (const name of names) assert.ok(css.includes(`[data-colour="${colour(name)}"]`));
  for (let number = 0; number < 8; number += 1) assert.ok(css.includes(`[data-colour="${number}"]`));
});

test("only Medici is asked, and only once the row is in view", async () => {
  const logo = show({ id: 7 });
  report([{ isIntersecting: false, target: logo }]);
  await settle();
  assert.deepEqual(asked, []);
  await comeIntoView(logo);
  assert.deepEqual(asked, ["/api/logos/7"]);
  assert.equal(images[0].getAttribute("src"), "/api/logo?domain=brightloom.example");
});

test("the logo covers the letters only once it has loaded", async () => {
  const logo = show();
  await comeIntoView(logo);
  assert.equal(all(logo, "img").length, 0);
  loaded();
  assert.equal(all(logo, "img").length, 1);
});

test("the badge knows a drawing, which fills it, from a picture, which is never enlarged", async () => {
  for (const [size, drawing] of [[null, true], [180, false], [32, false]]) {
    answers = [{ ...FOUND, size }];
    const logo = show();
    await comeIntoView(logo);
    assert.equal((logo.getAttribute("class") ?? "").includes("has-logo"), false);
    loaded();
    assert.equal((logo.getAttribute("class") ?? "").includes("has-logo"), true);
    assert.equal((logo.getAttribute("class") ?? "").includes("is-drawing"), drawing);
  }
  const css = readFileSync(new URL("../../styles/logos.css", import.meta.url), "utf8");
  const rule = css.match(/\.company-logo img \{([^}]*)\}/)[1];
  assert.match(rule, /[^-]width: auto;/);
  assert.match(rule, /[^-]height: auto;/);
  assert.match(rule, /max-width: calc\(100% - /);
});

test("an icon with too few pixels leaves the letters", async () => {
  answers = [{ ...FOUND, size: SMALLEST_SHOWN - 1 }];
  const logo = show();
  await comeIntoView(logo);
  assert.deepEqual(images, []);
  assert.equal(text(logo), "BA");
});

test("an old logo stays until the sharper one that Medici looks for has loaded", async () => {
  const sharper = { ...FOUND, logo: `${FOUND.logo}&v=2` };
  answers = [{ ...FOUND, size: 48, looking: true }, sharper];
  const logo = show();
  await comeIntoView(logo);
  loaded();
  mock.timers.tick(RETRY_AFTER[0] * 1000);
  await comeIntoView(logo);
  assert.equal(asked.length, 2);
  assert.equal(all(logo, "img")[0].getAttribute("src"), FOUND.logo);
  loaded();
  assert.deepEqual(all(logo, "img").map((img) => img.getAttribute("src")), [sharper.logo]);
});

test("a row drawn again while Medici looks for a sharper logo shows the old one at once", async () => {
  answers = [{ ...FOUND, size: 48, looking: true }];
  await comeIntoView(show({ id: 77 }));
  const again = show({ id: 77 });
  await comeIntoView(again);
  assert.equal(asked.length, 1);
  loaded();
  assert.equal(all(again, "img")[0].getAttribute("src"), FOUND.logo);
});

test("the same logo is not loaded twice when a second look finds nothing new", async () => {
  answers = [{ ...FOUND, size: 48, looking: true }, { ...FOUND, size: 48 }];
  const logo = show();
  await comeIntoView(logo);
  loaded();
  mock.timers.tick(RETRY_AFTER[0] * 1000);
  await comeIntoView(logo);
  assert.equal(images.length, 1);
});

test("an address that is not Medici's own is never put in the page", async () => {
  for (const logo of ["https://cdn.example/i.png", "//cdn.example/i.png", "/api/listings", 5]) {
    answers = [{ logo, looking: false }];
    await comeIntoView(show());
  }
  assert.deepEqual(images, []);
});

test("a logo being looked for is asked about again a few times, then left", async () => {
  answers = [LOOKING];
  const logo = show();
  await comeIntoView(logo);
  let count = 1;
  for (const seconds of RETRY_AFTER) {
    assert.equal(text(logo), "BA");
    mock.timers.tick(seconds * 1000 - 1);
    await comeIntoView(logo);
    assert.equal(asked.length, count);
    mock.timers.tick(1);
    await comeIntoView(logo);
    count += 1;
    assert.equal(asked.length, count);
  }
  mock.timers.tick(24 * 3600 * 1000);
  await comeIntoView(logo);
  assert.equal(asked.length, count);
  assert.deepEqual(images, []);
});

test("when there is none, or Medici does not answer, the letters stay and nothing is asked again", async () => {
  for (const answer of [NONE, new TypeError("offline")]) {
    answers = [answer];
    asked = [];
    const logo = show();
    await comeIntoView(logo);
    mock.timers.tick(24 * 3600 * 1000);
    await comeIntoView(logo);
    assert.equal(asked.length, 1);
    assert.equal(text(logo), "BA");
  }
});

test("drawing the list again does not ask again sooner, and a row that left asks no more", async () => {
  answers = [LOOKING, FOUND];
  const first = show();
  const id = nextId;
  await comeIntoView(first);
  first.remove();
  const second = show({ id });
  await comeIntoView(second);
  assert.equal(asked.length, 1);
  mock.timers.tick(RETRY_AFTER[0] * 1000);
  assert.equal(watched.has(first), false);
  await comeIntoView(second);
  assert.equal(asked.length, 2);
  loaded();
  assert.equal(all(second, "img").length, 1);
});

test("nothing of the old logo service is left in the page", () => {
  for (const file of ["index.html", "src/app/monogram.js", "src/profile/keys.js", "src/legal/privacy.js"]) {
    const source = readFileSync(new URL(`../../${file}`, import.meta.url), "utf8");
    assert.doesNotMatch(source, /logo\.dev|logo-credit|MEDICI_LOGO_KEY/i, file);
  }
});
