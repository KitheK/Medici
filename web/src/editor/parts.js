// Pieces the email and resume editors share.

import { field, h } from "../app/dom.js";
import { icon } from "../app/icons.js";
import { toProfile } from "../profile/link.js";

/** The save line: "Saved", "Saving…", unsaved changes, or what went wrong with a way to try again. */
export function saveStatus(retry) {
  const line = h("p", { class: "save-state with-icon", role: "status" });
  const again = h(
    "button",
    { type: "button", class: "quiet small with-icon", onclick: retry },
    icon("refresh"),
    "Try saving again",
  );
  const el = h("div", { class: "save-line" }, line, again);
  again.hidden = true;

  function setLine(classes, ...children) {
    line.className = classes;
    line.replaceChildren(...children);
  }

  return {
    el,
    dirty() {
      again.hidden = true;
      line.classList.remove("is-spinning");
      setLine("save-state tone-strong with-icon", icon("write"), "Unsaved changes");
    },
    show(state, detail) {
      again.hidden = state !== "failed";
      line.classList.toggle("is-spinning", state === "saving");
      if (state === "saving") {
        setLine("save-state with-icon is-spinning", icon("refresh"), "Saving…");
      } else if (state === "saved") {
        setLine("save-state tone-good with-icon", icon("yes"), "Saved");
      } else if (state === "failed") {
        setLine(
          "save-state tone-warn with-icon",
          icon("caution"),
          `Not saved. ${detail.message} Your text is still here.`,
        );
      }
    },
  };
}

/** Copy feedback with icon and tone when it worked. */
export function copyFeedback(el) {
  return {
    copied() {
      el.className = "status tone-good with-icon";
      el.replaceChildren(icon("yes"), "Copied.");
    },
    failed() {
      el.className = "status tone-warn with-icon";
      el.replaceChildren(
        icon("caution"),
        "Your browser did not allow copying. Select the text instead.",
      );
    },
    clear() {
      el.className = "status";
      el.replaceChildren();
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
    h("p", { class: "with-icon" }, icon("caution"), problem.message),
    problem.problems?.length ? h("ul", {}, problem.problems.map((item) => h("li", {}, item))) : null,
    toProfile(problem),
  );
}

/** Its `stop` ends the wait before "Copied" goes away, for when the editor closes. */
export const copyButton = (label, read, copy, status) => {
  const feedback = typeof status.copied === "function" ? status : copyFeedback(status);
  let reset = null;
  const restore = (control) => {
    control.classList.remove("copied-state");
    control.replaceChildren(icon("copy"), label);
  };
  const el = h(
    "button",
    {
      type: "button",
      class: "quiet with-icon copy-btn",
      onclick: async (event) => {
        const control = event.currentTarget;
        if (reset) clearTimeout(reset);
        try {
          await copy(read());
          feedback.copied();
          control.classList.add("copied-state");
          control.replaceChildren(icon("copied"), label);
          reset = setTimeout(() => {
            restore(control);
            reset = null;
          }, 1800);
        } catch {
          feedback.failed();
        }
      },
    },
    icon("copy"),
    label,
  );
  return { el, stop: () => clearTimeout(reset) };
};