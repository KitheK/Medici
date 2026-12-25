// Add a job the sources missed.

import { field, h } from "../app/dom.js";

export function mountPaste(element, { api, go }) {
  const fields = {
    url: field({ label: "Link to the posting", type: "url", placeholder: "https://" }),
    company: field({ label: "Company" }),
    title: field({ label: "Job title" }),
    locations: field({ label: "Place", placeholder: "Toronto, ON" }),
    text: field({
      label: "Job text",
      rows: 10,
      hint: "Optional. The whole posting gives better contacts and drafts.",
    }),
  };
  let added = false;
  const status = h("p", { class: "status", role: "status" });
  const add = h("button", { type: "submit", class: "main", onclick: submit }, "Add this job");
  const read = (name) => fields[name].input.value.trim();

  async function submit(event) {
    event.preventDefault();
    for (const { setError } of Object.values(fields)) setError(null);
    add.disabled = true;
    status.textContent = "Adding…";
    try {
      const { listing } = await api.addListing({
        url: read("url"),
        company: read("company"),
        title: read("title"),
        locations: read("locations") ? [read("locations")] : [],
        text: read("text"),
      });
      added = true; // What was typed is saved, so leaving loses nothing.
      go(`#/listing/${listing.id}`);
    } catch (problem) {
      status.textContent = problem.message;
      const wrong = Object.keys(fields).filter((name) => problem.fields?.[name]);
      for (const name of wrong) fields[name].setError(problem.fields[name]);
      if (wrong.length) fields[wrong[0]].input.focus();
    } finally {
      add.disabled = false;
    }
  }

  element.replaceChildren(
    h("p", { class: "back" }, h("a", { href: "#/" }, "All listings")),
    h("h1", { tabindex: "-1" }, "Paste a job"),
    h(
      "form",
      { class: "narrow", novalidate: true, onsubmit: (event) => event.preventDefault() },
      Object.values(fields).map(({ row }) => row),
      h("div", { class: "save-bar" }, add, status),
    ),
  );
  return {
    unsaved: () => !added && Object.keys(fields).some((name) => read(name)) && element.isConnected,
    destroy() {},
  };
}
