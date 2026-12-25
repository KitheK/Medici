import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";

import { mountEditor } from "../../src/editor/index.js";
import { detail, fakeApi, person, Problem } from "../support/data.js";
import { all, button, click, field, installDom, settle, text, type } from "../support/dom.js";

const RESUME = {
  education: [{ school: "Fernhill College", degree: "BSc", dates: "2023 -- 2027", location: "" }],
  experience: [
    { employer: "Oakmoss Labs", title: "Intern", dates: "2025", location: "", bullets: ["Built a tool", "Fixed bugs"] },
    { employer: "Larkspur Co", title: "Helper", dates: "2024", location: "", bullets: [] },
  ],
  projects: [],
  skills: ["Python"],
};
// The user's own profile: the draft above uses their bullets word for word.
const PROFILE = {
  experience: [{ name: "Oakmoss Labs", title: "Intern", bullets: ["Built a tool", "Fixed bugs"] }],
  projects: [],
};
const EMAIL = { subject: "About the role", body: "Hi Marisol,\n\nThanks,\n[Your name]", person_id: 11 };

let root;
let copied;
beforeEach(() => {
  const document = installDom();
  root = document.createElement("div");
  document.body.append(root);
  copied = [];
  revoked = [];
});

/** A fake server that keeps what is saved, so a second mount shows it. */
function server({
  email = EMAIL,
  resume = RESUME,
  people = [person()],
  fail = () => null,
  answers = {},
  drafted = RESUME,
} = {}) {
  const saved = { email: structuredClone(email), resume: structuredClone(resume) };
  const warnings = { email: [], resume: [] };
  const { api, calls } = fakeApi({
    listing: () =>
      detail({
        people,
        drafts: Object.fromEntries(
          Object.entries(saved).map(([kind, content]) => [
            kind,
            content && { content, warnings: warnings[kind] },
          ]),
        ),
      }),
    saveDraft: (_id, kind, content) => {
      const problem = fail(kind, content);
      if (problem) return problem;
      saved[kind] = content;
      return { warnings: warnings[kind] };
    },
    createDraft: (_id, kind, options) => {
      const made = kind === "email"
        ? { subject: "Question", body: "Hello", person_id: options.person_id }
        : structuredClone(drafted);
      saved[kind] = made;
      return { draft: { content: made, warnings: [] } };
    },
    resumePdf: () => new Blob(["%PDF-1.4"], { type: "application/pdf" }),
    profile: PROFILE,
    ...answers,
  });
  return { api, calls, saved, warnings };
}

const urls = [];
let revoked = [];
const open = [];
afterEach(() => open.splice(0).forEach((editor) => editor.destroy()));
const mount = (api, extra = {}) => {
  const editor = mountEditor(root, {
    listingId: 1,
    personId: 11,
    api,
    delay: 0,
    copy: async (value) => copied.push(value),
    createUrl: (blob) => {
      urls.push(blob);
      return `blob:demo-${urls.length}`;
    },
    revokeUrl: (url) => revoked.push(url),
    ...extra,
  });
  open.push(editor);
  return editor;
};
const saves = (calls, kind) => calls.filter(([name, , which]) => name === "saveDraft" && which === kind);

test("says that drafts go with the listing", async () => {
  mount(server().api);
  await settle();
  assert.match(text(root), /deleted with this listing, in 13 days/);
});

test("the email saves as it is typed", async () => {
  const { api, calls, saved } = server();
  mount(api);
  await settle();
  assert.equal(field(root, "Subject").value, "About the role");
  await type(field(root, "Email"), "Hi Marisol,\n\nA question.\n\nRowan");
  await settle();
  assert.deepEqual(saved.email, { ...EMAIL, body: "Hi Marisol,\n\nA question.\n\nRowan" });
  assert.equal(saves(calls, "email").length, 1);
  assert.match(text(root), /Saved/);
});

test("edits survive a reload of the page", async () => {
  const { api } = server();
  const first = mount(api);
  await settle();
  await type(field(root, "Subject"), "A new subject");
  await first.flush();
  first.destroy();
  root.replaceChildren();
  mount(api);
  await settle();
  assert.equal(field(root, "Subject").value, "A new subject");
});

test("a failed save says so, keeps the text and saves on the next try", async () => {
  let down = true;
  const { api, saved } = server({
    fail: () => (down ? new Problem("Medici is not running.") : null),
  });
  const editor = mount(api);
  await settle();
  await type(field(root, "Email"), "Kept text");
  await settle();
  assert.match(text(root), /Not saved\. Medici is not running\./);
  assert.equal(field(root, "Email").value, "Kept text");
  assert.equal(editor.unsaved(), true);
  down = false;
  await click(root, "Try saving again");
  assert.equal(saved.email.body, "Kept text");
  assert.equal(editor.unsaved(), false);
});

test("leaving saves at once what is still waiting", async () => {
  const { api, saved } = server();
  const editor = mount(api, { delay: 60_000 });
  await settle();
  await type(field(root, "Subject"), "Typed just now");
  assert.equal(saved.email.subject, "About the role");
  await editor.flush();
  assert.equal(saved.email.subject, "Typed just now");
});

test("a warning shows and does not block saving", async () => {
  const { api, saved, warnings } = server();
  warnings.email = [{ section: "body", index: null, bullet: null, message: "Replace [Your name]." }];
  mount(api);
  await settle();
  assert.match(text(root), /Replace \[Your name\]\./);
  await type(field(root, "Email"), "Still saved");
  await settle();
  assert.equal(saved.email.body, "Still saved");
});

test("copy gives the subject or the email, and nothing can send it", async () => {
  mount(server().api);
  await settle();
  await click(root, "Copy subject");
  await click(root, "Copy email");
  assert.deepEqual(copied, [EMAIL.subject, EMAIL.body]);
  assert.match(text(root), /Copied\./);
  assert.equal(all(root, (el) => /send/i.test(text(el)) && el.tagName === "BUTTON").length, 0);
  assert.equal(all(root, (el) => /^mailto:/i.test(el.getAttribute("href") ?? "")).length, 0);
});

test("typing shows unsaved changes before the save finishes", async () => {
  const { api } = server();
  mount(api, { delay: 60_000 });
  await settle();
  await type(field(root, "Subject"), "—");
  assert.match(text(root), /Unsaved changes/);
});

test("resume preview can be hidden and shown again", async () => {
  const { api } = server();
  mount(api);
  await settle();
  const frame = all(root, "iframe")[0];
  assert.equal(frame.hidden, false);
  await click(root, "Hide preview");
  assert.equal(frame.hidden, true);
  await click(root, "Show preview");
  assert.equal(frame.hidden, false);
});

test("an email can be drafted for the chosen person", async () => {
  const { api, calls } = server({ email: null });
  mount(api);
  await settle();
  await click(root, "Draft an email to Marisol Fennimore");
  assert.deepEqual(calls.find(([name]) => name === "createDraft"), [
    "createDraft",
    1,
    "email",
    { person_id: 11 },
  ]);
  assert.equal(field(root, "Email").value, "Hello");
});

test("a rejected draft lists why", async () => {
  const rejected = Object.assign(new Problem("The draft broke a rule twice."), {
    problems: ["names a tool that is not in your facts: Fortran"],
  });
  const { api } = server({ email: null, answers: { createDraft: () => rejected } });
  mount(api);
  await settle();
  await click(root, "Draft an email to Marisol Fennimore");
  assert.match(text(root), /The draft broke a rule twice\./);
  assert.match(text(root), /names a tool that is not in your facts: Fortran/);
});

test("a draft written to someone else can be replaced, after asking", async () => {
  const other = person({ id: 12, name: "Rafi Castellane", label: "team" });
  const { api, calls } = server({ people: [person(), other] });
  mount(api, { personId: 12 });
  await settle();
  assert.match(text(root), /This email is to Marisol Fennimore/);
  await click(root, "Write to Rafi Castellane instead");
  assert.equal(calls.filter(([name]) => name === "createDraft").length, 0);
  await click(root, "Yes, replace it");
  assert.deepEqual(calls.find(([name]) => name === "createDraft")[3], {
    person_id: 12,
    replace: true,
  });
});

test("resume bullets and entries can be edited, added, moved and removed", async () => {
  const { api, saved } = server();
  mount(api);
  await settle();
  await type(field(root, "Experience 1, Bullet 2"), "Fixed 12 bugs");
  await click(root, "Add a bullet to Experience 2");
  await type(field(root, "Experience 2, Bullet 1"), "Sorted the shelves");
  await click(root, "Move Experience 2 up");
  await click(root, "Remove Experience 2, bullet 1");
  await settle();
  assert.deepEqual(saved.resume.experience.map((entry) => entry.employer), [
    "Larkspur Co",
    "Oakmoss Labs",
  ]);
  assert.deepEqual(saved.resume.experience[0].bullets, ["Sorted the shelves"]);
  assert.deepEqual(saved.resume.experience[1].bullets, ["Fixed 12 bugs"]);
  await click(root, "Add an education entry");
  await click(root, "Remove Education 1");
  await settle();
  assert.equal(saved.resume.education.length, 1);
  assert.equal(saved.resume.education[0].school, "");
});

test("a skill can be added and a project filled in", async () => {
  const { api, saved } = server();
  mount(api);
  await settle();
  await click(root, "Add a skill");
  await type(field(root, "Skill 2"), "SQL");
  await click(root, "Add a project");
  await type(field(root, "Project 1, Name"), "Bus board");
  await type(field(root, "Project 1, Tools"), "Python, SQL");
  await settle();
  assert.deepEqual(saved.resume.skills, ["Python", "SQL"]);
  assert.deepEqual(saved.resume.projects[0].tools, ["Python", "SQL"]);
});

test("warnings sit beside the item they concern", async () => {
  const { api, warnings } = server();
  warnings.resume = [
    { section: "experience", index: 0, bullet: 1, message: '"12" is not in your facts.' },
    { section: "experience", index: 1, bullet: null, message: 'employer: "Larkspur Co" is new.' },
    { section: null, index: null, bullet: null, message: "Add your own facts." },
  ];
  mount(api);
  await settle();
  const near = (label) => text(field(root, label).parentNode.parentNode);
  assert.match(near("Experience 1, Bullet 2"), /"12" is not in your facts/);
  assert.doesNotMatch(near("Experience 1, Bullet 1"), /not in your facts/);
  const second = all(root, (el) => el.getAttribute("data-entry") === "experience-1")[0];
  assert.match(text(second), /"Larkspur Co" is new/);
  assert.match(text(root), /Add your own facts\./);
});

test("the PDF is previewed and can be downloaded", async () => {
  const { api } = server();
  mount(api);
  await settle();
  const frame = all(root, "iframe")[0];
  assert.match(frame.getAttribute("src"), /^blob:demo-/);
  assert.equal(frame.getAttribute("title"), "Resume preview");
  await click(root, "Download PDF");
  const link = all(root, (el) => el.getAttribute("download") === "resume.pdf");
  assert.equal(link.length, 0, "the download link is used and removed at once");
});

test("a PDF that cannot be made shows the reason as given, and editing goes on", async () => {
  const tooWide = new Problem("Experience 1, bullet 2 is too wide. Shorten it.");
  const { api } = server({ answers: { resumePdf: () => tooWide } });
  mount(api);
  await settle();
  assert.match(text(root), /Experience 1, bullet 2 is too wide\. Shorten it\./);
  field(root, "Experience 1, Bullet 2");
});

test("a resume can be drafted when there is none", async () => {
  const { api } = server({ resume: null });
  mount(api);
  await settle();
  await click(root, "Draft a resume");
  assert.equal(field(root, "Experience 1, Employer").value, "Oakmoss Labs");
});

test("with nobody chosen yet the email waits, and the resume still works", async () => {
  const { api } = server({ email: null, people: [] });
  mount(api, { personId: null });
  await settle();
  assert.match(text(root), /Find contacts first/);
  button(root, "Download PDF");
});

test("a new draft that rewords a bullet waits for each decision before the editor or a PDF", async () => {
  const reworded = structuredClone(RESUME);
  reworded.experience[0].bullets = ["Built a Python tool for the team", "Fixed bugs"];
  const { api, calls, saved } = server({ resume: null, drafted: reworded });
  mount(api);
  await settle();
  await click(root, "Draft a resume");
  assert.match(text(root), /Check the changed bullets/);
  assert.match(text(root), /Your profile Built a tool Draft Built a Python tool for the team/);
  assert.equal(all(root, (el) => el.tagName === "BUTTON" && text(el) === "Download PDF").length, 0);
  assert.equal(calls.filter(([name]) => name === "resumePdf").length, 0);
  assert.throws(() => field(root, "Experience 1, Employer"));

  await click(root, "Reject bullet 1");
  await click(root, "Use these bullets");
  assert.deepEqual(saved.resume.experience[0].bullets, ["Built a tool", "Fixed bugs"]);
  assert.equal(field(root, "Experience 1, Employer").value, "Oakmoss Labs");
});

test("a draft that only uses your own bullets goes straight to the editor", async () => {
  const { api } = server({ resume: null });
  mount(api);
  await settle();
  await click(root, "Draft a resume");
  assert.doesNotMatch(text(root), /Check the changed bullets/);
  assert.equal(field(root, "Experience 1, Employer").value, "Oakmoss Labs");
  button(root, "Download PDF"); // the start screen gave the button back to the editor
});

test("when the profile cannot be read the draft is not shown until they can", async () => {
  let fails = true;
  const reworded = structuredClone(RESUME);
  reworded.experience[0].bullets = ["Built a Python tool for the team"];
  const { api } = server({
    resume: null,
    drafted: reworded,
    answers: { profile: () => (fails ? new Problem("offline") : PROFILE) },
  });
  mount(api);
  await settle();
  await click(root, "Draft a resume");
  assert.match(text(root), /could not read your profile/);
  assert.throws(() => field(root, "Experience 1, Employer"));
  fails = false;
  await click(root, "Try again");
  assert.match(text(root), /Check the changed bullets/);
});

test("the resume editor keeps awards, courses, links, certificates and languages", async () => {
  const full = structuredClone(RESUME);
  Object.assign(full.education[0], { awards: ["Entrance Award, 2023"], courses: ["Databases", "Networks"] });
  full.projects = [{ name: "Tidepool", dates: "2026", link: "https://example.test/tidepool", tools: [], bullets: [] }];
  full.certificates = ["First Aid"];
  full.spoken_languages = ["French"];
  const { api, saved } = server({ resume: full });
  mount(api);
  await settle();
  assert.equal(field(root, "Education 1, Relevant courses").value, "Databases\nNetworks");
  await type(field(root, "Education 1, Awards"), "Entrance Award, 2023\n\n Second Award ");
  await type(field(root, "Project 1, Link"), "https://example.test/tide");
  await type(field(root, "Spoken language 1"), "English");
  await click(root, "Add a certificate");
  await type(field(root, "Certificate 2"), "Food Handler");
  await click(root, "Remove Certificate 1");
  assert.deepEqual(saved.resume.education[0].awards, ["Entrance Award, 2023", "Second Award"]);
  assert.deepEqual(saved.resume.education[0].courses, ["Databases", "Networks"]);
  assert.equal(saved.resume.projects[0].link, "https://example.test/tide");
  assert.deepEqual(saved.resume.certificates, ["Food Handler"]);
  assert.deepEqual(saved.resume.spoken_languages, ["English"]);
});

test("a resume saved before those existed opens, and can be given them", async () => {
  const { api, saved } = server(); // RESUME has none of them
  mount(api);
  await settle();
  assert.equal(field(root, "Education 1, Awards").value, "");
  await click(root, "Add a spoken language");
  await type(field(root, "Spoken language 1"), "French");
  assert.deepEqual(saved.resume.spoken_languages, ["French"]);
  assert.deepEqual(saved.resume.certificates, []);
  assert.equal(saved.resume.experience[0].employer, "Oakmoss Labs");
});

test("closing the editor leaves no timer: what waits is saved, and the PDF's memory is given back", async (t) => {
  const { api, calls, saved } = server();
  const editor = mount(api, { delay: 5000 });
  await settle();
  await click(root, "Download PDF");
  t.mock.timers.enable({ apis: ["setTimeout"] });
  await type(field(root, "Subject"), "Typed just now");
  await click(root, "Copy subject");
  const before = calls.length;
  editor.flush();
  editor.destroy();
  t.mock.timers.tick(120_000);
  t.mock.timers.reset();
  await settle();
  assert.equal(saved.email.subject, "Typed just now");
  assert.equal(calls.length, before + 1, "one save, and no preview after it");
  assert.equal(new Set(revoked).size, 2);
});

test("a missing key leads to Keys in the profile", async () => {
  const { api } = server({
    email: null,
    answers: { createDraft: new Problem("The model is not set up.", { code: "model_not_set_up" }) },
  });
  mount(api);
  await settle();
  await click(root, "Draft an email to Marisol Fennimore");
  assert.equal(button(root, "Open Keys").getAttribute("href"), "#/profile/keys");
});

test("a resume over one page names bullets to leave out, leads to them and removes nothing", async () => {
  const problem = new Problem("The resume is longer than one page.", { code: "too_long" });
  problem.problems = ["Experience 1, Bullet 2: “Fixed bugs” shares no words with the posting."];
  const { api, calls } = server({ answers: { resumePdf: problem } });
  mount(api);
  await settle();
  assert.match(text(root), /longer than one page.*You could leave one out.*“Fixed bugs” shares no words/);
  await click(root, "Go to Experience 1, Bullet 2");
  assert.equal(document.activeElement.value, "Fixed bugs");
  assert.equal(saves(calls, "resume").length, 0);
});
