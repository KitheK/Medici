// What the profile is ready for, what is missing, how much it holds, and the resume it makes.

import { failed, h, loading, plural } from "../app/dom.js";
import { icon } from "../app/icons.js";

export const ready = true;

const USES = { people: "Finding people", emails: "Writing emails", resume: "Making a resume" };
const SKILL_GROUPS = ["languages", "frameworks", "tools", "other"];

/** `sections` names the sections that can be opened; `jump` is told which field a link is for. */
export function mount(
  element,
  {
    api,
    sections = [],
    jump = () => {},
    createUrl = (blob) => URL.createObjectURL(blob),
    revokeUrl = (url) => URL.revokeObjectURL(url),
  },
) {
  let alive = true;
  let made = null;
  const body = h("div", { class: "profile-body" });

  function missingItem({ section, field, message: text }) {
    if (!sections.includes(section)) return h("li", {}, text);
    const onclick = (event) => {
      // A link opened in a new tab must not move the focus in this one.
      if (!event.ctrlKey && !event.metaKey && !event.shiftKey) jump({ section, field });
    };
    return h("li", {}, h("a", { href: `#/profile/${section}`, onclick }, text));
  }

  const readyRow = ({ for: use, missing }) =>
    h(
      "li",
      { class: "ready-row" },
      h(
        "div",
        { class: "ready-head" },
        h("h3", {}, USES[use] ?? use),
        missing.length
          ? h("span", { class: "tag" }, `${plural(missing.length, "thing")} missing`)
          : h("span", { class: "tag good" }, icon("yes"), "Ready"),
      ),
      missing.length ? h("ul", { class: "missing" }, missing.map(missingItem)) : null,
    );

  const count = (number, one, many) =>
    h(
      "div",
      { class: "stat-card" },
      h("strong", {}, String(number)),
      h("span", { class: "muted" }, number === 1 ? one : many),
    );

  function show(profile) {
    const skills = SKILL_GROUPS.reduce((sum, group) => sum + (profile.skills[group]?.length ?? 0), 0);
    body.replaceChildren(
      h("section", {}, h("h2", {}, "Ready for"), h("ul", { class: "ready" }, profile.ready.map(readyRow))),
      h(
        "section",
        {},
        h("h2", {}, "What you have entered"),
        h(
          "div",
          { class: "profile-counts" },
          count(profile.education.length, "School", "Schools"),
          count(profile.experience.length, "Job", "Jobs"),
          count(profile.projects.length, "Project", "Projects"),
          count(skills, "Skill or tool", "Skills and tools"),
        ),
      ),
      previewPart(),
    );
  }

  function previewPart() {
    const answer = h("div", { class: "profile-preview" });
    const button = h(
      "button",
      { type: "button", class: "quiet with-icon", onclick: preview },
      icon("resume"),
      "Preview my resume",
    );

    let busy = false;
    async function preview() {
      if (busy) return;
      busy = true;
      answer.replaceChildren(loading("Making the PDF…"));
      try {
        const blob = await api.profilePdf();
        if (!alive) return;
        if (made) revokeUrl(made);
        made = createUrl(blob);
        answer.replaceChildren(
          h("a", { class: "button small with-icon", href: made, download: "resume.pdf" }, icon("download"), "Download PDF"),
          h("iframe", { class: "pdf", title: "Resume preview", src: made }),
        );
      } catch (problem) {
        if (!alive) return;
        answer.replaceChildren(
          h(
            "div",
            { class: "notice", role: "alert" },
            h("p", {}, problem.message),
            problem.problems?.length ? h("ul", {}, problem.problems.map((text) => h("li", {}, text))) : null,
          ),
        );
      } finally {
        busy = false;
      }
    }

    return h(
      "section",
      {},
      h("h2", {}, "Your resume"),
      h("p", { class: "muted" }, "A PDF of your facts exactly as you entered them, made on this computer."),
      button,
      answer,
    );
  }

  async function load() {
    body.replaceChildren(loading("Loading your profile…"));
    let profile;
    try {
      profile = await api.profile();
    } catch (problem) {
      if (alive) body.replaceChildren(failed(problem.message, load));
      return;
    }
    if (alive) show(profile);
  }

  element.replaceChildren(
    h("h1", { tabindex: "-1" }, "Your profile"),
    h("p", { class: "lead" }, "Emails and resumes use only what you enter here."),
    body,
  );
  load();
  return {
    unsaved: () => false,
    destroy() {
      alive = false;
      if (made) revokeUrl(made);
    },
  };
}
