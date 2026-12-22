// People lane: contacts, research, notes, copy-only scripts.

import { h, loading, wait } from "../app/dom.js";
import { loadNotes, loadOutreach, saveNote, saveOutreach } from "../app/storage.js";
import { personCard } from "./card.js";

function callScript(person, listing) {
  const company = listing?.company ?? "the company";
  const title = listing?.title ?? "this role";
  return [
    `Hi ${person.name},`,
    "",
    `I'm exploring the ${title} opening at ${company}. Your work as ${person.role_text} stood out while I read the team page.`,
    "",
    "Would you have a few minutes this week for a brief call about how your team hires for this role?",
    "",
    "Thank you,",
    "[Your name]",
  ].join("\n");
}

function outreachDraft(person, listing) {
  const company = listing?.company ?? "the company";
  const email = person.email ?? "[address when available]";
  return [
    `Subject: ${listing?.title ?? "Role"} at ${company}`,
    "",
    `Hi ${person.name},`,
    "",
    `I'm tailoring an application for ${listing?.title ?? "the role"} at ${company}. I enjoyed reading your bio on the careers site.`,
    "",
    "If you're open to it, I'd appreciate any guidance on what the team values most in candidates.",
    "",
    "Best,",
    "[Your name]",
    "",
    `(Draft to review locally — ${email}, labelled unverified until you confirm the format.)`,
  ].join("\n");
}

export function mountPeopleLane(
  element,
  {
    api,
    listingId,
    listing: initialListing,
    now = () => new Date(),
    poll = () => wait(3000),
    copy = (text) => navigator.clipboard.writeText(text),
    onWrite,
  },
) {
  let alive = true;
  let listing = initialListing;
  let people = [];
  let notes = loadNotes();
  let outreach = loadOutreach();

  const news = h("div", { role: "status" });
  const find = h("button", { type: "button", class: "btn btn-main", onclick: research }, "Find contacts");
  const cards = h("div", { class: "stack" });
  const prompt = h("div", { class: "ai-prompt", hidden: true });

  element.replaceChildren(
    h(
      "div",
      { class: "lane-head" },
      h("span", { class: "lane-label" }, "People to reach"),
      h("span", { class: "tag" }, "0 ready"),
    ),
    find,
    news,
    prompt,
    cards,
  );

  const tag = element.querySelector(".tag");

  function findButton({ busy = false } = {}) {
    find.disabled = busy;
    find.textContent = busy ? "Looking…" : people.length ? "Look again" : "Find contacts";
    find.className = people.length ? "btn btn-quiet" : "btn btn-main";
  }

  function drawPeople(noteFor = null, note = "") {
    tag.textContent = people.length ? `${people.length} ready` : "Waiting";
    prompt.hidden = people.length > 0;
    if (people.length === 0) {
      prompt.replaceChildren(
        h("span", { class: "ai-prompt-icon", "aria-hidden": "true" }, "✦"),
        h("strong", {}, "Want the people behind this role?"),
        h(
          "p",
          {},
          "Run research to surface up to three contacts with source links and an unverified email guess.",
        ),
      );
      cards.replaceChildren();
      return;
    }
    const made = people.map((person) => {
      const noteField = h("textarea", {
        rows: "2",
        placeholder: "Private note (saved locally)",
        "aria-label": `Note about ${person.name}`,
      });
      noteField.value = notes[person.id] ?? "";
      noteField.addEventListener("input", () => {
        notes = saveNote(person.id, noteField.value);
      });
      const actions = {
        copy: async (address) => copy(address),
        mark: async (status) => {
          const { person: next } = await api.markGuess(person.id, status);
          people = people.map((other) => (other.id === next.id ? next : other));
          drawPeople(next.id, status === "wrong" && next.email ? "Try the alternate next." : "");
        },
        remove: async () => {
          await api.optOut(person.id);
          people = people.filter((other) => other.id !== person.id);
          drawPeople();
          news.replaceChildren(h("p", { class: "notice" }, "Removed."));
        },
        write: () => onWrite?.(person.id),
        copyCall: async () => copy(callScript(person, listing)),
        copyOutreach: async () => copy(outreachDraft(person, listing)),
      };
      const card = personCard(person, actions, {
        note: person.id === noteFor ? note : "",
        listing,
        outreach: outreach[person.id],
        onOutreach: (status) => {
          outreach = saveOutreach(person.id, status);
        },
      });
      card.el.append(noteField);
      return card;
    });
    cards.replaceChildren(...made.map((card) => card.el));
    made.find((_, index) => people[index]?.id === noteFor)?.focus?.();
  }

  async function research() {
    findButton({ busy: true });
    news.replaceChildren(
      loading("Looking for a recruiter and two team members. This can take a few minutes."),
    );
    try {
      const data = await api.research(listingId);
      if (alive) {
        people = data.people;
        listing = data.listing ?? listing;
        news.replaceChildren();
        findButton();
        drawPeople();
      }
    } catch (problem) {
      if (problem.code === "already_running") await follow();
      else if (alive) {
        findButton();
        news.replaceChildren(h("p", { class: "notice problem", role: "alert" }, problem.message));
      }
    }
  }

  async function follow() {
    findButton({ busy: true });
    let data = { researching: true };
    while (data.researching) {
      await poll();
      if (!alive) return;
      data = await api.listing(listingId);
    }
    if (alive) {
      people = data.people;
      listing = data.listing ?? listing;
      news.replaceChildren();
      findButton();
      drawPeople();
    }
  }

  async function load(detail) {
    people = detail.people ?? [];
    findButton();
    drawPeople();
    if (detail.researching) await follow();
  }

  return {
    load,
    destroy() {
      alive = false;
    },
    flush: async () => {},
  };
}
