// Pieces the email and resume editors share.

import { field, h } from "../app/dom.js";
import { icon } from "../app/icons.js";

/** The save line: "Saved", "Saving…", or what went wrong with a way to try again. */
export function saveStatus(retry) {
  const line = h("p", { class: "save-state", role: "status" });
  const again = h("button", { type: "button", class: "quiet small", onclick: retry }, "Try saving again");
  const el = h("div", { class: "save-line" }, line, again);
  again.hidden = true;
  return {
    el,
    show(state, detail) {
      again.hidden = state !== "failed";
      line.classList?.toggle?.("problem", state === "failed");
      if (state === "saving") line.textContent = "Saving…";
      if (state === "saved") line.textContent = "Saved";
      if (state === "failed") {
        line.textContent = `Not saved. ${detail.message} Your text is still here.`;
      }
    },
  };
}

/** A box for warnings; `fill` replaces what it shows. Warnings never stop a save. */
export function warningBox() {
  const el = h("ul", { class: "warnings", "aria-live": "polite" });
  return {
    el,
    fill(messages) {
      el.replaceChildren(...messages.map((message) => h("li", {}, message)));
    },
  };
}

/** A labelled input whose label starts with words only screen readers need, such as "Experience 2,". */
export function quietField({ context, label, ...rest }) {
  const made = field({ label: "", ...rest });
  const name = made.row.childNodes[0]; // the label comes first
  const hidden = h("span", { class: "visually-hidden" }, label ? `${context},` : context);
  name.replaceChildren(...(label ? [hidden, " ", label] : [hidden]));
  return made;
}

export function problemNotice(problem) {
  return h(
    "div",
    { class: "notice problem", role: "alert" },
    h("p", {}, problem.message),
    problem.problems?.length ? h("ul", {}, problem.problems.map((item) => h("li", {}, item))) : null,
    problem.code === "facts_needed" ? h("p", {}, h("a", { href: "#/facts" }, "Add your facts")) : null,
  );
}

export const copyButton = (label, read, copy, status) =>
  h(
    "button",
    {
      type: "button",
      class: "quiet",
      onclick: async () => {
        try {
          await copy(read());
          status.textContent = "Copied.";
        } catch {
          status.textContent = "Your browser did not allow copying. Select the text instead.";
        }
      },
    },
    icon("copy"),
    label,
  );
