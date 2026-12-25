// Edit the draft email and resume for one listing. Copy and download only: nothing is sent.

import { failed, h, loading } from "../app/dom.js";
import { emailEditor } from "./email.js";
import { resumeEditor } from "./resume.js";

function addStyles() {
  if (typeof document.querySelector !== "function") return;
  if (document.querySelector('link[data-editor-styles]')) return;
  const href = new URL("./editor.css", import.meta.url).pathname;
  document.head.append(h("link", { rel: "stylesheet", href, "data-editor-styles": true }));
}

const deletedWhen = (days) => (days <= 1 ? "at the end of today" : `in ${days} days`);

/**
 * Mount the editor in `element`. Returns `flush()` (save now), `unsaved()` and `destroy()`.
 * The rest of the options are for tests: `delay` before saving, `copy`, `createUrl`, `revokeUrl`.
 */
export function mountEditor(
  element,
  {
    listingId,
    personId,
    api,
    contactsSearched = () => false,
    delay = 700,
    copy = (text) => navigator.clipboard.writeText(text),
    createUrl = (blob) => URL.createObjectURL(blob),
    revokeUrl = (url) => URL.revokeObjectURL(url),
  },
) {
  addStyles();
  let alive = true;
  let parts = [];
  const flushAll = (options) => Promise.all(parts.map((part) => part.flush(options)));
  const onLeave = () => flushAll({ last: true });
  globalThis.window?.addEventListener?.("pagehide", onLeave);

  async function load() {
    element.replaceChildren(loading("Loading the drafts…"));
    let data;
    try {
      data = await api.listing(listingId);
    } catch (problem) {
      if (alive) element.replaceChildren(failed(problem.message, load));
      return;
    }
    if (!alive) return;
    const common = { listingId, api, delay };
    const email = emailEditor({
      ...common,
      personId,
      people: data.people,
      draft: data.drafts.email,
      copy,
      contactsSearched: contactsSearched(),
    });
    const resume = resumeEditor({ ...common, draft: data.drafts.resume, createUrl, revokeUrl });
    parts = [email, resume];
    element.replaceChildren(
      h(
        "div",
        { class: "editor" },
        h("h2", {}, "Drafts"),
        h(
          "p",
          { class: "muted" },
          `Saved as you type. Drafts are deleted with this listing, ${deletedWhen(data.listing.days_left)}.`,
        ),
        email.el,
        resume.el,
      ),
    );
  }

  load();
  return {
    flush: () => flushAll(),
    unsaved: () => parts.some((part) => part.unsaved()),
    destroy() {
      alive = false;
      globalThis.window?.removeEventListener?.("pagehide", onLeave);
      parts.forEach((part) => part.destroy?.());
    },
  };
}
