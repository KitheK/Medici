// What Medici keeps, for how long, and how to remove someone (E8-2).
// Each statement is checked against the code in docs/privacy-notice.md. The wording is a draft
// until the legal read (E0-2).

import { h } from "../app/dom.js";
import { icon } from "../app/icons.js";
import { draftNote } from "./links.js";

const item = (shape, words) => h("li", { class: "with-icon" }, icon(shape), words);

export function mountPrivacy(element) {
  element.replaceChildren(
    h(
      "article",
      { class: "prose-page" },
      h("p", { class: "eyebrow with-icon" }, icon("privacy"), "Trust"),
      h("h1", { tabindex: "-1" }, "Privacy"),
      draftNote(),
      h(
        "p",
        { class: "lead with-icon" },
        icon("lock"),
        "Medici runs on this computer. What it finds stays on this computer too.",
      ),
      h("h2", { class: "with-icon" }, icon("facts"), "What Medici collects"),
      h(
        "ul",
        {},
        item("roles", "Job listings from its sources, and any you paste."),
        item(
          "people",
          "For a role you open: at most one recruiter and two team members named on public pages, with their role, the page and the words that name them, and a guessed email address marked unverified.",
        ),
        item(
          "saved",
          "The people you save, with their company, role, the page and the words that name them. Someone is saved only when you click Save on their card.",
        ),
        item("facts", "The facts about you that you enter in your profile, for drafts and resumes."),
        item(
          "filters",
          "Your preferences: places, remote work, words to show or hide in the role list, how your emails end, and the theme.",
        ),
      ),
      h("h2", { class: "with-icon" }, icon("search"), "What leaves this computer"),
      h(
        "ul",
        {},
        item(
          "search",
          "Medici reads public web pages, such as postings and company sites, and follows each site's robots.txt. When it refreshes the list, it opens the page of each job that came without a description, once. When you look for people, it may first read the company's page on a job board, or its home page, to find the company's own website.",
        ),
        item(
          "lock",
          "To search the web, read those pages and write drafts, it sends the posting, text from those pages and, for drafts, your facts to the AI services you choose. The next part says more.",
        ),
        item(
          "facts",
          "If you fill your profile from a resume, you can paste its text or choose a file. A file is turned into text on this computer: the file itself is never sent anywhere or kept. Medici then takes out your name, email addresses, phone numbers and links, and shows you what is left. Only after you agree does that text go to the AI service you chose for writing and reading, to be sorted into sections. The city in your profile is taken out only at the top of the text and on lines with other contact details, because elsewhere it is usually where a school or a job is. Read it first: a detail written in an unusual way can be missed. Medici does not keep the text, and saves only the suggestions you tick.",
        ),
        item("filters", "Your preferences never leave this computer. Medici adds the end of an email itself."),
        item(
          "roles",
          "To show a company's logo, Medici reads the icon from that company's own site, once, or from the image server that site uses. To find the site, it may read the company's page on a job board, or try an address in the job's text or the likely one, such as its name with .com. It uses such an address only if it carries the company's name or its page names the company. It sends nothing about you, a person or the role. To turn logos off, set MEDICI_LOGOS to off in the terminal.",
        ),
        item(
          "no",
          "To guess an address it asks DNS whether the company's domain takes mail. It never contacts a mail server or the person.",
        ),
      ),
      h("h2", { class: "with-icon" }, icon("lock"), "The AI services you choose"),
      h(
        "p",
        {},
        "You choose one service to write and read, and one to search the web, or none, under ",
        h("a", { href: "#/profile/keys" }, "Keys"),
        ". Without a key, nothing goes to any of them. Medici never moves to another service by itself. Medici never adds your name, email, phone, links or city to what it sends. What each service does with what it gets, as its own pages said on 26 December 2026:",
      ),
      h(
        "ul",
        {},
        item(
          "facts",
          "Anthropic: says it does not keep what is sent by default for the model Medici uses, and does not train on it without your permission. It can also search the web.",
        ),
        item(
          "facts",
          "OpenAI: Medici tells it not to store requests. It may still keep them for up to a month to check for abuse. It does not train on them unless you allow it. It can also search the web.",
        ),
        item(
          "caution",
          "Gemini: Medici tells it not to store requests, and never searches the web with it. On the free tier Google uses what is sent to improve its products, and people may read it. So Medici asks you to use a key from a project with billing on, and cannot check that itself.",
        ),
      ),
      h("h2", { class: "with-icon" }, icon("people"), "An AI app you connect"),
      h(
        "p",
        {},
        "Medici can offer its tools to another AI app on this computer, through MCP. Nothing is connected until you set it up in that app. The app then sees what Medici's tools return: roles, the people found with their names, quotes and unverified email guesses, and drafts. It passes it to its own provider, under that provider's rules, not Medici's. It is never given a key, and your own name, email, phone and links are taken out. Your city stays where a posting or a quote already names it, and nothing says that it is yours; it is taken out of your emails and resumes. Opt-outs are checked there too, but what the app has already seen is out of Medici's reach.",
      ),
      h("h2", { class: "with-icon" }, icon("time"), "What is kept, and for how long"),
      h(
        "ul",
        {},
        item(
          "remove",
          "Each listing is deleted 14 days after Medici adds it, with the people found for it and its drafts.",
        ),
        item(
          "saved",
          "Someone you saved is deleted 180 days after their page was last checked, or as soon as you delete them or they opt out. Medici checks pages again only when you run that command.",
        ),
        item("facts", "Your facts and preferences stay until you change or delete them in your profile."),
        item(
          "lock",
          "Any keys you add stay in your account's own settings folder on this computer, not in the database, until you remove them. The key behind the opt-out list always stays.",
        ),
        item(
          "roles",
          "A company's logo stays on this computer until you delete everything, so that its site is asked only once. This browser may keep its own copy for up to a month.",
        ),
        item(
          "lock",
          "This browser keeps your light or dark choice, the theme from your preferences, the time of your last visit, and which listings you saved and how far each application got. Those marks hold listing numbers only and go when their listing does.",
        ),
      ),
      h("h2", { class: "with-icon" }, icon("download"), "Your copy, and deleting it"),
      h(
        "p",
        {},
        h("a", { href: "#/profile/data" }, "Your data"),
        " in ",
        h("a", { href: "#/profile" }, "your profile"),
        " counts what is stored, and does the rest:",
      ),
      h(
        "ul",
        {},
        item(
          "download",
          "Download gives you one file with your facts, preferences, drafts and saved people. It never holds a key. It does hold other people's details, so keep it private.",
        ),
        item("remove", "Delete my facts removes the facts about you, and nothing else."),
        item(
          "remove",
          "Delete everything removes your facts, preferences, drafts, saved people, the keys saved here, company logos and this browser's marks. Opt-outs and their key stay, so that nobody who asked to be left out is suggested again. Open roles stay too, with the people found for them, for the rest of their 14 days.",
        ),
      ),
      h("h2", { class: "with-icon" }, icon("remove"), "Removing someone"),
      h(
        "p",
        {},
        "Use Remove this person on their card. They are removed from every listing and from your saved people, with any email drafted to them, and Medici will not suggest them again.",
      ),
      h(
        "p",
        {},
        "If someone asks by email or another way, record it on the ",
        h("a", { href: "#/opt-out" }, "Opt out"),
        " page with their name and company, and their email if you have it.",
      ),
      h(
        "p",
        { class: "with-icon" },
        icon("lock"),
        "The opt-out list keeps a keyed hash of each, not the name, company or email itself, so it can recognise the person without holding their details. Every job description is checked against it when it is saved, and one that names the person is not kept. A first name alone, or a nickname, is not recognised.",
      ),
      h("h2", { class: "with-icon" }, icon("caution"), "What Medici never does"),
      h(
        "p",
        { class: "with-icon" },
        icon("no"),
        "It never sends an email, a message or a connection request for you. Copy buttons put text on your clipboard, and nothing else.",
      ),
      h("p", {}, h("a", { href: "#/", class: "with-icon" }, icon("back"), "Back to roles")),
    ),
  );
  return { destroy() {} };
}
