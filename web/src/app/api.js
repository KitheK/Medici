// The only file that talks to the Medici server.

export class ApiProblem extends Error {
  constructor(message, { code = "failed", status = 0, fields = {}, problems = [] } = {}) {
    super(message);
    this.name = "ApiProblem";
    this.code = code;
    this.status = status;
    this.fields = fields;
    this.problems = problems;
  }
}

export function createApi(request = (path, options) => fetch(path, options)) {
  async function ask(method, path, data, options = {}) {
    let answer;
    try {
      answer = await request(path, {
        method,
        ...(data === undefined
          ? {}
          : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }),
        ...options,
      });
    } catch {
      throw new ApiProblem("Medici is not running. Start it again, then try once more.", {
        code: "offline",
      });
    }
    if (answer.ok) return answer;
    let error = {};
    try {
      error = (await answer.json()).error ?? {};
    } catch {
      // The answer was not JSON; the general message below is all there is to say.
    }
    throw new ApiProblem(error.message ?? "Something went wrong in Medici.", {
      code: error.code,
      status: answer.status,
      fields: error.fields,
      problems: error.problems,
    });
  }
  const get = async (path) => (await ask("GET", path)).json();
  const post = async (path, data = {}) => (await ask("POST", path, data)).json();
  const put = async (path, data, options) => (await ask("PUT", path, data, options)).json();

  return {
    listings: () => get("/api/listings"),
    listing: (id) => get(`/api/listings/${id}`),
    fit: (id) => get(`/api/listings/${id}/fit`),
    /** `{logo, size, looking}`: where the company's logo is, or null, its pixels along the longer side, or null for a
     * drawing, and whether to ask again. */
    logo: (id) => get(`/api/logos/${id}`),
    addListing: (job) => post("/api/listings", job),
    research: (id) => post(`/api/listings/${id}/research`),
    markGuess: (personId, status) => post(`/api/people/${personId}/guess`, { status }),
    optOut: (personId) => post(`/api/people/${personId}/opt-out`),
    savePerson: (personId) => post(`/api/people/${personId}/save`),
    saved: () => get("/api/saved"),
    exportSaved: () => get("/api/saved/export"),
    deleteSaved: (savedId) => post(`/api/saved/${savedId}/delete`),
    deleteAllSaved: () => post("/api/saved/delete-all"),
    /** Someone asked to be left out: their name and company, and their email if known. */
    recordOptOut: ({ name, company, email }) =>
      post("/api/opt-out", { name, company, email: email || null }),
    createDraft: (id, kind, options = {}) => post(`/api/listings/${id}/drafts/${kind}`, options),
    /** `last` lets the browser finish the save while the page closes. */
    saveDraft: (id, kind, content, { last = false } = {}) =>
      put(`/api/listings/${id}/drafts/${kind}`, content, last ? { keepalive: true } : {}),
    resumePdf: async (id) => (await ask("GET", `/api/listings/${id}/resume.pdf`)).blob(),
    // Agreed in docs/frontend-plan.md.
    keys: () => get("/api/keys"),
    saveKey: (name, value) => put(`/api/keys/${name}`, { value }),
    testKey: (name) => post(`/api/keys/${name}/test`),
    createKey: (name) => post(`/api/keys/${name}/create`),
    deleteKey: (name) => post(`/api/keys/${name}/delete`),
    // Agreed in docs/providers-plan.md. `search` is null for no web search.
    providers: () => get("/api/providers"),
    saveProviders: (writing, search, agreed) => put("/api/providers", { writing, search, agreed }),
    profile: () => get("/api/profile"),
    saveProfile: (section, version, value) => put(`/api/profile/${section}`, { version, value }),
    /** First cleans the text and shows it. A second request sends it to the model. */
    suggestProfile: (text, name, { send = false } = {}) =>
      post("/api/profile/suggest", { text, name, send }),
    /** The bytes of a resume file. Medici answers with its text and keeps neither. */
    readResume: async (bytes) =>
      (
        await ask("POST", "/api/profile/read-file", undefined, {
          headers: { "Content-Type": "application/octet-stream" },
          body: bytes,
        })
      ).json(),
    profilePdf: async () => (await ask("GET", "/api/profile/preview.pdf")).blob(),
    dataSummary: () => get("/api/data"),
    exportData: () => get("/api/data/export"),
    deleteData: (what) => post("/api/data/delete", { what }),
    refreshState: () => get("/api/refresh"),
    refresh: () => post("/api/refresh"),
  };
}
