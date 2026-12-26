// The answer of /api/providers, as pinned by tests/api/test_providers.py. Every note is invented.

const NOTE = "People may read what you send. Use a project with billing on.";

/** `keys` gives the state of the keys that are set. */
export const providers = ({ keys = {}, agreed = [], ...over } = {}) => ({
  providers: [
    ["anthropic", "Anthropic", true, null],
    ["openai", "OpenAI", true, null],
    ["gemini", "Gemini", false, NOTE],
  ].map(([name, label, can_search, agreement]) => ({
    name,
    label,
    key: keys[name] ?? "not_set",
    can_search,
    model: `${name}-model`,
    agreement,
    agreed: agreed.includes(name),
  })),
  writing: "anthropic",
  search: "anthropic",
  from: "medici",
  ...over,
});
