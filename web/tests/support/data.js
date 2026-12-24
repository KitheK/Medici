// Invented payloads in the shapes pinned by tests/api/test_contract.py.

export const NOW = new Date("2026-12-21T15:00:00Z");

export const listing = (over = {}) => ({
  id: 1,
  source: "simplify",
  company: "Brightloom Analytics",
  title: "Data engineering intern",
  url: "https://jobs.example.test/brightloom/1",
  locations: ["Toronto, ON"],
  posted_at: "2026-12-19T12:00:00+00:00",
  added_at: "2026-12-20T12:00:00+00:00",
  expires_at: "2027-01-03T12:00:00+00:00",
  days_left: 13,
  contact_count: 0,
  ...over,
});

export const person = (over = {}) => ({
  id: 11,
  name: "Marisol Fennimore",
  role_text: "Early talent recruiter",
  label: "recruiter",
  confidence: "high",
  source_url: "https://brightloom.example.test/team",
  excerpt: "Marisol Fennimore, Early talent recruiter",
  company_confirmed: true,
  email: "marisol.fennimore@brightloom.example.test",
  email_alternate: "mfennimore@brightloom.example.test",
  email_label: "unverified",
  email_sources: ["https://formats.example.test/a", "https://directory.example.test/b"],
  email_sources_agree: true,
  no_guess_reason: null,
  guess_status: "unconfirmed",
  saved: false,
  ...over,
});

export const savedPerson = (over = {}) => ({
  id: 5,
  name: "Marisol Fennimore",
  company: "Brightloom Analytics",
  role_text: "Early talent recruiter",
  source_url: "https://brightloom.example.test/team",
  excerpt: "Marisol Fennimore, Early talent recruiter",
  saved_at: "2026-12-01T12:00:00+00:00",
  last_verified_at: "2026-12-19T12:00:00+00:00",
  expires_at: "2027-06-17T12:00:00+00:00",
  stale_since: null,
  ...over,
});

export const refresh = (over = {}) => ({
  running: false,
  last_run_at: "2026-12-21T12:00:00+00:00",
  added: 0,
  removed: 0,
  failed: [],
  ...over,
});

export const detail = (over = {}) => ({
  listing: { ...listing(), description: "We build things." },
  people: [],
  drafts: { email: null, resume: null },
  researching: false,
  ...over,
});

export class Problem extends Error {
  constructor(message, { code = "failed", fields = {} } = {}) {
    super(message);
    this.code = code;
    this.fields = fields;
  }
}

/** An api object that records calls. Each answer is a value, an Error to throw, or a function. */
export function fakeApi(answers) {
  const calls = [];
  const api = new Proxy(
    {},
    {
      get: (_target, name) => async (...args) => {
        calls.push([name, ...args]);
        if (!(name in answers)) throw new Error(`unexpected call: ${String(name)}`);
        const answer = answers[name];
        const value = typeof answer === "function" ? await answer(...args) : answer;
        if (value instanceof Error) throw value;
        return structuredClone(value);
      },
    },
  );
  return { api, calls };
}
