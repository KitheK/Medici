// One person: who they are, the address to try, and the evidence for both.

import { h, link, siteOf } from "../app/dom.js";
import { icon } from "../app/icons.js";

const CONFIDENCE = { high: "High confidence", medium: "Medium confidence", low: "Low confidence" };
// The same three colours everywhere: dark for strong, teal for some, vermilion for take care.
const CONFIDENCE_TONE = { high: "strong", medium: "good", low: "warn" };
const WHY = {
  recruiter: "Shown because their role suggests they recruit for jobs like this one.",
  team: "Shown because their role looks close to this job's team.",
};

const listed = (parts) =>
  parts.flatMap((part, index) => {
    if (index === 0) return [part];
    return [index === parts.length - 1 ? " and " : ", ", part];
  });

/** An address may wrap before its "@", never inside the domain. */
function breakable(address) {
  const at = address.lastIndexOf("@");
  return at > 0 ? [address.slice(0, at), h("wbr"), address.slice(at)] : [address];
}

function formatSources(person) {
  const sources = person.email_sources
    .map((address) => link(address, siteOf(address)))
    .filter(Boolean);
  if (!person.email || sources.length === 0) return null;
  const disagree = person.email_sources_agree === false;
  return h(
    "p",
    { class: disagree ? "caution" : "muted" },
    disagree
      ? `These ${sources.length} sources disagree on how the company writes addresses: `
      : `Address format from ${sources.length === 1 ? "one source" : `${sources.length} sources`}: `,
    listed(sources),
    ".",
  );
}

/** How sure Medici is about a person, and whether the company's own site confirms them. */
export function confidenceTag(person) {
  return h(
    "span",
    { class: `tag ${CONFIDENCE_TONE[person.confidence] ?? ""}` },
    icon(person.confidence === "low" ? "caution" : "yes"),
    CONFIDENCE[person.confidence],
  );
}

export function confirmedTag(person) {
  const confirmed = person.company_confirmed;
  return h(
    "span",
    { class: confirmed ? "tag good" : "tag warn" },
    icon(confirmed ? "yes" : "caution"),
    confirmed ? "Confirmed on the company's site" : "Not confirmed by the company",
  );
}

function evidence(person) {
  const searchOnly = !person.company_confirmed && person.confidence === "low";
  return h(
    "div",
    { class: "evidence" },
    h(
      "p",
      {},
      WHY[person.label],
      " ",
      confidenceTag(person),
    ),
    searchOnly
      ? h(
          "p",
          { class: "muted caution-line with-icon" },
          icon("caution"),
          "Found by web search, not on the company's own site. Check that they still work there.",
        )
      : null,
    h("p", { class: "eyebrow proof-label" }, "Quoted proof"),
    h("blockquote", {}, person.excerpt),
    h(
      "p",
      { class: "sourced" },
      confirmedTag(person),
      link(person.source_url, [icon("external"), `Source: ${siteOf(person.source_url)}`]),
    ),
    formatSources(person),
  );
}

/** `actions` are { copy, mark, save, remove, write }. When one fails, its message is shown here. */
export function personCard(person, actions, { note = "" } = {}) {
  const status = h("p", { class: "status", role: "status", tabindex: "-1" }, note);

  function action(label, does, { style = "quiet", name, done = "", mark = null, success = null } = {}) {
    const control = h(
      "button",
      { type: "button", class: style, "aria-label": name },
      mark ? icon(mark) : null,
      label,
    );
    let reset = null;
    control.addEventListener("click", async () => {
      control.disabled = true;
      if (reset) clearTimeout(reset);
      try {
        await does();
        if (success) {
          control.classList.add(success.stateClass ?? "");
          control.replaceChildren(icon(success.icon), success.label);
          reset = setTimeout(() => {
            control.classList.remove(success.stateClass ?? "");
            control.replaceChildren(mark ? icon(mark) : null, label);
            reset = null;
          }, success.ms ?? 1600);
        }
        status.textContent = done;
      } catch (problem) {
        status.textContent = problem.message;
      } finally {
        control.disabled = false;
      }
    });
    return control;
  }

  const copy = (address, style) =>
    action("Copy", () => actions.copy(address), {
      style: `${style} copy-btn`.trim(),
      name: `Copy ${address}`,
      done: "Copied.",
      mark: "copy",
      success: { icon: "copied", label: "Copied", ms: 1600, stateClass: "copied-state" },
    });

  function guess() {
    if (!person.email) {
      const why = (person.no_guess_reason ?? "there is too little to go on").replace(/\.$/, "");
      return h("p", { class: "no-guess with-icon" }, icon("info"), `No email guess: ${why}.`);
    }
    const worked = person.guess_status === "confirmed";
    const second = worked ? null : person.email_alternate;
    return h(
      "div",
      { class: "email" },
      h("p", { class: "address with-icon" }, icon("email"), h("span", {}, breakable(person.email))),
      h(
        "p",
        { class: "address-note" },
        // Every guess keeps this label: the user's word is shown first, and Medici still checked nothing.
        worked
          ? [
              h("span", { class: "tag good" }, icon("yes"), "You marked this address as working"),
              h("span", { class: "tag" }, `${person.email_label} by Medici`),
            ]
          : h("span", { class: "tag warn" }, icon("caution"), person.email_label),
      ),
      h(
        "div",
        { class: "actions" },
        copy(person.email, "main"),
        worked
          ? null
          : action("This address worked", () => actions.mark("confirmed"), { mark: "yes" }),
        action("Wrong address", () => actions.mark("wrong"), { mark: "no" }),
      ),
      second
        ? h(
            "p",
            { class: "second" },
            h("span", {}, "Second option"),
            h("span", { class: "second-address" }, breakable(second)),
            h("span", { class: "tag warn" }, icon("caution"), person.email_label),
            copy(second, "quiet small"),
          )
        : null,
    );
  }

  function removal() {
    const box = h("div", { class: "removal" });
    const ask = h(
      "button",
      { type: "button", class: "quiet small" },
      icon("remove"),
      "Remove this person",
    );
    const keep = h("button", { type: "button", class: "quiet small" }, "Keep");
    ask.addEventListener("click", () => {
      box.replaceChildren(
        h(
          "p",
          {},
          "This removes them from every listing, with any email drafted to them. They will not come back.",
        ),
        h(
          "div",
          { class: "actions" },
          action("Yes, remove", actions.remove, { style: "danger small", mark: "remove" }),
          keep,
        ),
      );
      keep.focus();
    });
    keep.addEventListener("click", () => {
      box.replaceChildren(ask);
      ask.focus();
    });
    box.append(ask);
    return box;
  }

  const recruiter = person.label === "recruiter";
  const el = h(
    "article",
    { class: recruiter ? "card first" : "card" },
    h(
      "p",
      { class: "kind" },
      icon(recruiter ? "recruiter" : "people"),
      recruiter ? "Suspected recruiter" : "Team member",
    ),
    h("h3", {}, person.name),
    h("p", { class: "role" }, person.role_text),
    evidence(person),
    guess(),
    status,
    h(
      "div",
      { class: "card-foot" },
      h(
        "button",
        {
          type: "button",
          class: "quiet small",
          "aria-label": `Write to ${person.name}`,
          onclick: actions.write,
        },
        icon("write"),
        "Write an email",
      ),
      person.saved
        ? h(
            "a",
            { href: "#/saved", class: "button quiet small" },
            icon("saved", { filled: true }),
            "On your saved list",
          )
        : action("Save", actions.save, {
            style: "quiet small",
            name: `Save ${person.name}`,
            mark: "saved",
          }),
      removal(),
    ),
  );
  return { el, focus: () => status.focus() };
}
