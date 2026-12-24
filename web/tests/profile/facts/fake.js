// An invented profile, and a fake of the profile answers agreed in docs/frontend-plan.md.
import { fakeApi, Problem } from "../../support/data.js";

export const profile = (over = {}) => ({
  version: 7,
  about: {
    name: "Wren Talbot-Ashe",
    email: "wren@example.test",
    phone: "",
    city: "Halifax",
    links: ["https://example.test/wren"],
  },
  education: [
    {
      name: "Fernhill College",
      degree: "BSc",
      location: "",
      start: "Sep 2023",
      end: "Apr 2027",
      expected: true,
      awards: ["Dean's List, 2025"],
      courses: [],
    },
  ],
  experience: [
    job("Oakmoss Labs", { bullets: ["Built a tool", "Fixed a bug"] }),
    job("Tidewater Press"),
    job("Quillfeather"),
  ],
  projects: [
    { name: "Tern", start: "", end: "", link: "", tools: ["Python", "SQL"], bullets: ["Made it"] },
  ],
  skills: { languages: ["Python", "Go"], frameworks: [], tools: ["Git"], other: [], certificates: [], spoken: ["French"] },
  preferences: { places: [], remote: "any", show_words: [], hide_words: [], sign_off: "", theme: "system" },
  ready: [
    { for: "people", missing: [{ section: "keys", field: "anthropic", message: "Add your Anthropic key" }] },
    { for: "emails", missing: [] },
    {
      for: "resume",
      missing: [
        { section: "about", field: "phone", message: "Add your phone" },
        { section: "projects", field: "", message: "Add a project" },
      ],
    },
  ],
  ...over,
});

export function job(name, over = {}) {
  return { name, title: "", location: "", start: "", end: "", current: false, kind: "", bullets: [], ...over };
}

/** Saves like the server: one version for everything, and an old one is refused. */
export function server(start = profile(), answers = {}) {
  const state = { profile: start };
  const { api, calls } = fakeApi({
    profile: () => state.profile,
    saveProfile: (section, version, value) => {
      if (version !== state.profile.version) {
        return new Problem("The profile changed.", { code: "changed_elsewhere" });
      }
      state.profile = { ...state.profile, version: version + 1, [section]: value };
      return state.profile;
    },
    ...answers,
  });
  return { api, calls, state, saves: () => calls.filter(([name]) => name === "saveProfile") };
}
