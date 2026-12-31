// What in your profile fits one role. The server compares the words; this only shows its answer.

import { h, link } from "../app/dom.js";
import { icon } from "../app/icons.js";

const LEVELS = {
  strong: { tag: "strong", mark: "have", words: "Strong match" },
  some: { tag: "good", mark: "yes", words: "Some match" },
  none: { tag: "", mark: "lack", words: "No shared words" },
};
const KINDS = { education: "Education", experience: "Job", projects: "Project" };
const MOST_WORDS = 6;
// A longer profile starts folded away, whole, so that the drafts below stay near.
const MOST_OPEN = 4;

/** How many of the skills the posting names are yours. The header and the panel both use it. */
export function countSkills(fit) {
  const asked = fit?.asked ?? [];
  return { have: asked.filter((skill) => skill.have).length, named: asked.length };
}

/** A profile that was read and is empty: the server would only answer that it needs facts. */
export function nothingToCompare(profile) {
  if (!profile) return false;
  const { education, experience, projects, skills } = profile;
  const { languages, frameworks, tools, other } = skills ?? {};
  return ![education, experience, projects, languages, frameworks, tools, other].some((list) => list?.length);
}

const level = (name) => {
  const { tag, mark, words } = LEVELS[name] ?? LEVELS.none;
  return h("span", { class: `tag ${tag}` }, icon(mark), words);
};

function matchedWords(words) {
  if (!words.length) return null;
  const more = words.length - MOST_WORDS;
  const shown = words.slice(0, MOST_WORDS).join(", ");
  const text = more > 0 ? `${shown} and ${more} more` : shown;
  return h("span", { class: "fit-words muted" }, `Shares: ${text}`);
}

const chips = (skills, tone, mark) =>
  h(
    "ul",
    { class: "chips" },
    skills.map(({ skill }) => h("li", { class: `tag ${tone}` }, icon(mark), skill)),
  );

const toSkills = (words) => h("a", { href: "#/profile/skills" }, words);

function askedPart(fit) {
  const { have, named } = countSkills(fit);
  if (!named) return h("p", { class: "muted" }, "Medici found no skill names in it.");
  const lacking = fit.asked.filter((skill) => !skill.have);
  return h(
    "div",
    { class: "fit-skills" },
    h("p", {}, `${have} of ${named} skills named in the posting are in your profile.`),
    have ? h("h3", {}, "In your profile") : null,
    have ? chips(fit.asked.filter((skill) => skill.have), "good", "have") : null,
    lacking.length ? h("h3", {}, "Not in your profile") : null,
    lacking.length ? chips(lacking, "warn", "lack") : null,
    lacking.length
      ? h(
          "p",
          { class: "hint" },
          "If you have used one of these, add it to ",
          toSkills("your skills"),
          ". It is never added to a resume for you.",
        )
      : null,
  );
}

function itemRow(item, profile) {
  const entry = profile?.[item.section]?.[item.index];
  const texts = entry?.[item.section === "education" ? "courses" : "bullets"] ?? [];
  const detail = entry?.[item.section === "education" ? "degree" : "title"];
  const what = item.section === "education" ? "course" : "point";
  const heading = [
    h(
      "span",
      { class: "fit-name" },
      h("span", { class: "eyebrow" }, KINDS[item.section]),
      h("strong", {}, item.name),
      detail ? h("span", { class: "muted" }, detail) : null,
    ),
    level(item.level),
    matchedWords(item.matched),
  ];
  if (!item.points.length) return h("li", { class: "fit-item" }, h("div", { class: "fit-head" }, heading));
  const fitting = item.points.filter((point) => point.level !== "none").length;
  return h(
    "li",
    { class: "fit-item" },
    h("div", { class: "fit-head" }, heading),
    h(
      "details",
      {},
      h(
        "summary",
        {},
        icon("chevronDown"),
        `${fitting} of ${item.points.length} ${what}${item.points.length === 1 ? "" : "s"} ${fitting === 1 ? "shares" : "share"} words`,
        h("span", { class: "visually-hidden" }, ` in ${item.name}`),
      ),
      h(
        "ul",
        { class: "fit-points" },
        item.points.map((point) =>
          h(
            "li",
            {},
            h("span", {}, texts[point.index] ?? `${what === "course" ? "Course" : "Point"} ${point.index + 1}`),
            h("span", { class: "fit-mark" }, level(point.level), matchedWords(point.matched)),
          ),
        ),
      ),
    ),
  );
}

/** "2 strong, 1 some, 3 with no shared words", leaving out what there is none of. */
function countLevels(items) {
  const count = (name) => items.filter((item) => item.level === name).length;
  return [["strong", "strong"], ["some", "some"], ["none", "with no shared words"]]
    .filter(([name]) => count(name))
    .map(([name, words]) => `${count(name)} ${words}`)
    .join(", ");
}

const panel = (...children) =>
  h(
    "section",
    { class: "panel fit", "aria-labelledby": "fit-heading" },
    h("h2", { class: "with-icon", id: "fit-heading" }, icon("match"), "What fits this role"),
    ...children,
  );

/** The part before there is anything to compare: an empty profile, or an answer that failed. */
export function fitProblem(problem) {
  if (problem?.code === "facts_needed") {
    return panel(
      h("p", {}, "Your profile is empty. Fill it in to see which parts of it this posting names."),
      h(
        "p",
        { class: "actions" },
        h("a", { href: "#/profile/import", class: "button quiet with-icon" }, icon("resume"), "Paste or upload a resume"),
        h("a", { href: "#/profile", class: "button quiet with-icon" }, icon("facts"), "Open your profile"),
      ),
    );
  }
  return panel(
    h(
      "p",
      { class: "muted with-icon", role: "status" },
      icon("caution"),
      "Medici could not compare this role with your profile. Open this role again to retry.",
    ),
  );
}

/** Each part of the profile with its level, and the skills the posting names. */
export function fitPanel(fit, { profile, listing }) {
  return panel(
    h("p", { class: "muted" }, "This is a match of words, not a prediction of your chances."),
    fit.basis === "title"
      ? h(
          "div",
          { class: "notice" },
          h(
            "p",
            {},
            listing.description_left_out
              ? "The description was not kept, so only its title was compared."
              : "This role came without a description, so only its title was compared.",
          ),
          listing.description_left_out ? null : h(
            "p",
            {},
            "To compare all of it, copy the text of the ",
            link(listing.url, "original posting") ?? "original posting",
            " and ",
            h("a", { href: "#/add" }, "paste the job"),
            " with the same link.",
          ),
        )
      : null,
    askedPart(fit),
    fit.items.length
      ? h(
          "details",
          { class: "fit-parts", open: fit.items.length <= MOST_OPEN },
          h("summary", {}, icon("chevronDown"), `Your profile, part by part: ${countLevels(fit.items)}`),
          h("ul", { class: "fit-items" }, fit.items.map((item) => itemRow(item, profile))),
        )
      : h(
          "p",
          { class: "hint" },
          "Your profile has only skills so far. ",
          h("a", { href: "#/profile/experience" }, "Add a job"),
          " or ",
          h("a", { href: "#/profile/projects" }, "a project"),
          " to compare those too.",
        ),
  );
}
