import assert from "node:assert/strict";
import { test } from "node:test";

import { matchSkills, skillsOf } from "../../src/app/skills.js";

const facts = {
  skills: { languages: ["Python"], frameworks: ["Flask"], tools: [], other: ["SQL", "Git"], certificates: ["First Aid"] },
  projects: [{ name: "Board", tools: ["python", "Docker"] }],
};

test("your skills come from your tools and your projects, once each", () => {
  assert.deepEqual(skillsOf(facts), ["Python", "Flask", "SQL", "Git", "Docker"]);
  assert.deepEqual(skillsOf(null), []);
});

test("counts the skills the posting names, in the order it names them", () => {
  const posting = "You will write C++ and Python services, use SQL and Kubernetes, and AWS.";
  const result = matchSkills(posting, facts);
  assert.deepEqual(result.have, ["Python", "SQL"]);
  assert.deepEqual(result.missing, ["C++", "Kubernetes", "AWS"]);
  assert.equal(result.named, 5);
});

test("a skill must stand as a word: C is not found in C++, CSS or Cloud", () => {
  const result = matchSkills("Experience with C++, CSS and Cloud tools.", {});
  assert.deepEqual(result.missing, ["C++", "CSS"]);
  assert.deepEqual(matchSkills("Strong C and Go skills.", {}).missing, ["C", "Go"]);
});

test("no posting text or no facts gives an empty tally, not an error", () => {
  assert.deepEqual(matchSkills(undefined, facts), { have: [], missing: [], named: 0 });
  assert.deepEqual(matchSkills("Python", undefined).missing, ["Python"]);
});

test("skills that are also words count only as written: Go, not go", () => {
  const result = matchSkills("You will go far and rest well. We use Go and Rust.", {});
  assert.deepEqual(result.missing, ["Go", "Rust"]);
  assert.deepEqual(matchSkills("Get some rest.", {}).missing, []);
});
