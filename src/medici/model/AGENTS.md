# Model client

Issues: E2-1, E2-7, E13-6, E15-4, E17-1. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

One interface for every AI provider: JSON that matches a schema, plain text, and tool calls. Callers ask for
the client the user chose and never know which it is.

## Produce

- `client.py`: the `ModelClient` protocol (`complete_json`, `complete_text`, `next_turn`) and its errors.
- `turns.py`: what a conversation with tools is made of, the same for every provider.
- `providers.py`: the list of providers: where each client is, its key, its default model, prices, whether it
  can search for people, and what the user has to agree to.
- `anthropic_client.py`, `openai_client.py`, `gemini_client.py`: one client for each. `openai_compatible_client.py`
  is for a model on this computer, in tests with invented data.
- `config.py`: `client_from_env(env=None) -> ModelClient`. Callers get their client here.
- `http.py`: the shared POST helper. It refuses redirects, skips proxies for loopback addresses, and keeps keys
  and response text out of errors.
- `fake.py`: deterministic fake for tests.
- Retry once on schema-invalid output, then raise `ModelError`. Never loop.

## Choosing the provider

The user chooses on the Keys page (`medici.settings.choice`). Settings in the terminal win:

| Setting | Meaning |
|---|---|
| `MEDICI_MODEL_PROVIDER` | `anthropic`, `openai`, `gemini` or `local` |
| `MEDICI_SEARCH_PROVIDER` | `anthropic`, `openai` or `none`. Without it, the provider that writes, if it can search |
| `MEDICI_MODEL` | Model name for the provider above. Required for `local` |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY` | Keys; without them, the ones stored on this computer |
| `MEDICI_LOCAL_MODEL_API_KEY`, `MEDICI_LOCAL_BASE_URL` | The local model. The address must be a loopback address |

## Adding a provider

The owner must approve it first. Then: one client file, one entry in `PROVIDERS`, and one case in
`tests/model/test_client_contract.py`. A web search client only if the service returns text from the source,
which quotes are checked against, and its terms allow keeping it.

## Rules for this area

- Never fall back to another provider after a failure: raise `ModelError`.
- Refuse an unapproved provider, missing key or missing model name before sending any request.
- No key, prompt or response in an error or a log. Use `raise ... from None` when the cause could hold one.
- Every HTTP client must pass `tests/model/test_client_contract.py`; add new clients to its `CASES`.

- Validate every response against the supplied JSON schema before returning it.
- Prompts carry untrusted page text only inside clearly delimited data blocks; the system prompt says to treat that block as data.
- Do not log prompts or responses (they can contain names and emails). Log token counts only.
- No network calls in tests: use `fake.py`.

## Neighbours

- Used by: posting, contacts, resume/prompt, batch

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use `fixtures/` and the fake model client; never the live web or a real model in tests.
