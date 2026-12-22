// One person: who they are, the address to try, and the evidence for both.

import { h, link, siteOf } from "../app/dom.js";

const CONFIDENCE = { high: "High confidence", medium: "Medium confidence", low: "Low confidence" };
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

function evidence(person) {
  const confirmed = person.company_confirmed;
  return h(
    "div",
    { class: "evidence" },
    h("p", {}, WHY[person.label], " ", h("strong", {}, CONFIDENCE[person.confidence]), "."),
    h("blockquote", {}, person.excerpt),
    h(
      "p",
      { class: "sourced" },
      h(
        "span",
        { class: confirmed ? "tag good" : "tag warn" },
        confirmed ? "Confirmed on the company's site" : "Not confirmed by the company",
      ),
      link(person.source_url, `Source: ${siteOf(person.source_url)}`),
    ),
    formatSources(person),
  );
}

/** `actions` are { copy, mark, remove, write }. When one fails, its message is shown here. */
export function personCard(person, actions, { note = "" } = {}) {
  const status = h("p", { class: "status", role: "status", tabindex: "-1" }, note);

  function action(label, does, { style = "btn btn-quiet", name, done = "Copied." } = {}) {
    const control = h("button", { type: "button", class: style, "aria-label": name ?? label }, label);
    control.addEventListener("click", async () => {
      control.disabled = true;
      try {
        await does();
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
      style,
      name: `Copy ${address}`,
      done: "Copied.",
    });

  function guess() {
    if (!person.email) {
      const why = (person.no_guess_reason ?? "there is too little to go on").replace(/\.$/, "");
      return h("p", { class: "no-guess" }, `No email guess: ${why}.`);
    }
    const worked = person.guess_status === "confirmed";
    const second = worked ? null : person.email_alternate;
    return h(
      "div",
      { class: "email" },
      h("p", { class: "address" }, breakable(person.email)),
      h(
        "p",
        { class: "address-note" },
        h("span", { class: "tag" }, person.email_label),
        worked ? h("span", { class: "tag good" }, "You marked this address as working") : null,
      ),
      h(
        "div",
        { class: "actions" },
        copy(person.email, "main"),
        worked ? null : action("This address worked", () => actions.mark("confirmed")),
        action("Wrong address", () => actions.mark("wrong")),
      ),
      second
        ? h(
            "p",
            { class: "second" },
            h("span", {}, "Second option"),
            h("span", { class: "second-address" }, breakable(second)),
            h("span", { class: "tag" }, person.email_label),
            copy(second, "quiet small"),
          )
        : null,
    );
  }

  function removal() {
    const box = h("div", { class: "removal" });
    const ask = h("button", { type: "button", class: "quiet small" }, "Remove this person");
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
          action("Yes, remove", actions.remove, { style: "danger small" }),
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

  const scriptActions = [];
  if (actions.copyCall) {
    scriptActions.push(
      action("Copy call script", actions.copyCall, {
        style: "btn btn-quiet",
        name: `Copy call script for ${person.name}`,
        done: "Saved locally.",
      }),
    );
  }
  if (actions.copyOutreach) {
    scriptActions.push(
      action("Copy outreach draft", actions.copyOutreach, {
        style: "btn btn-quiet",
        name: `Copy outreach draft for ${person.name}`,
        done: "Saved locally.",
      }),
    );
  }

  const recruiter = person.label === "recruiter";
  const el = h(
    "article",
    { class: recruiter ? "contact-card first" : "contact-card" },
    h("p", { class: "kind" }, recruiter ? "Suspected recruiter" : "Team member"),
    h("h3", {}, person.name),
    h("p", { class: "contact-role" }, person.role_text),
    guess(),
    status,
    evidence(person),
    h(
      "div",
      { class: "card-foot row" },
      ...scriptActions,
      actions.write
        ? h(
            "button",
            {
              type: "button",
              class: "btn btn-quiet",
              "aria-label": `Write to ${person.name}`,
              onclick: actions.write,
            },
            "Write an email",
          )
        : null,
      removal(),
    ),
  );
  return { el, focus: () => status.focus() };
}
