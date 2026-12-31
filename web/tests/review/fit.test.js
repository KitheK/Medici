import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { countSkills, fitPanel } from "../../src/review/fit.js";
import { listing } from "../support/data.js";
import { all, button, installDom, text } from "../support/dom.js";

beforeEach(() => installDom());

const PROFILE = {
  education: [{ name: "Fernhill College", degree: "BSc", courses: ["Databases"] }],
  experience: [{ name: "Oakmoss Labs", title: "Web intern", bullets: ["Built a site in Python", "Watered plants"] }],
  projects: [{ name: "Kite", bullets: [] }],
};
const item = (over) => ({ section: "projects", index: 0, name: "Kite", level: "none", matched: [], points: [], ...over });
const FIT = {
  basis: "description",
  asked: [{ skill: "Python", have: true }, { skill: "Docker", have: false }],
  items: [
    item({
      section: "education", name: "Fernhill College", level: "some", matched: ["database"],
      points: [{ index: 0, level: "some", matched: ["database"] }],
    }),
    item({
      section: "experience", name: "Oakmoss Labs", level: "strong", matched: ["Python", "site"],
      points: [
        { index: 0, level: "strong", matched: ["Python", "site"] },
        { index: 1, level: "none", matched: [] },
      ],
    }),
    item(),
  ],
};
const show = (over = {}, profile = PROFILE) => fitPanel({ ...FIT, ...over }, { profile, listing: listing() });
const rows = (el) => all(el, (node) => node.getAttribute("class") === "fit-item").map(text);

test("each part shows its level in words, its matched words and its points", () => {
  const [school, job, project] = rows(show());
  assert.match(school, /^Education Fernhill College BSc Some match Shares: database 1 of 1 course shares words/);
  assert.match(job, /^Job Oakmoss Labs Web intern Strong match Shares: Python, site 1 of 2 points shares words/);
  assert.match(job, /Built a site in Python Strong match Shares: Python, site Watered plants No shared words$/);
  assert.equal(project, "Project Kite No shared words");
});

test("the points are folded away, and so is the whole list of a long profile", () => {
  const folds = (el) => all(el, "details").map((node) => node.getAttribute("open"));
  assert.deepEqual(folds(show()), ["", null, null]);
  const long = show({ items: Array.from({ length: 5 }, (_, index) => item({ index })) });
  assert.deepEqual(folds(long), [null]);
  assert.match(text(long), /part by part: 5 with no shared words/);
});

test("says once that it is a match of words and not a prediction, with no percentages", () => {
  const words = text(show());
  assert.equal(words.match(/not a prediction/g).length, 1);
  assert.doesNotMatch(words, /%|score/i);
});

test("a skill that is lacking is shown, and links to the skills in the profile", () => {
  const el = show();
  assert.match(text(el), /Not in your profile Docker/);
  assert.match(text(el), /never added to a resume for you/);
  assert.equal(button(el, "your skills").getAttribute("href"), "#/profile/skills");
});

test("a role with only a title says so, with the posting and a way to paste the job", () => {
  const el = show({ basis: "title", asked: [] });
  assert.match(text(el), /only its title was compared/);
  assert.equal(button(el, "original posting").getAttribute("href"), listing().url);
  assert.equal(button(el, "paste the job").getAttribute("href"), "#/add");
  assert.match(text(el), /found no skill names/);
  assert.doesNotMatch(text(show()), /only its title/);
});

test("a role whose text was left out does not advise pasting it, which cannot work", () => {
  const left = listing({ description: null, description_left_out: true });
  const el = fitPanel({ ...FIT, basis: "title", asked: [] }, { profile: PROFILE, listing: left });
  assert.match(text(el), /only its title was compared/);
  assert.doesNotMatch(text(el), /paste the job|came without/);
});

test("long lists of words are cut short with a count, and text is only ever text", () => {
  const matched = ["<b>a</b>", ..."bcdefgh"];
  const [row] = rows(show({ items: [item({ level: "strong", matched })] }));
  assert.match(row, /<b>a<\/b>, b, c, d, e, f and 2 more/);
});

test("without the profile's own words the points are numbered; a profile of skills alone is helped on", () => {
  assert.match(rows(show({}, null))[1], /Point 1 Strong match/);
  assert.match(text(show({ items: [] })), /only skills so far/);
});

test("counts skills, also when there is no answer", () => {
  assert.deepEqual(countSkills(FIT), { have: 1, named: 2 });
  assert.deepEqual(countSkills({ problem: {} }), { have: 0, named: 0 });
  assert.deepEqual(countSkills(null), { have: 0, named: 0 });
});
