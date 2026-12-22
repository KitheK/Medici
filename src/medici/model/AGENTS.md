# Model client

Issues: E2-1, E2-7, E13-6. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

One typed client for every model call in Medici. Production uses Claude Haiku 5.5 (`claude-haiku-5-5`) with JSON-schema structured outputs; a local model sits behind the same interface for tests and offline work.

## Produce

- `client.py`: `ModelClient` protocol with `complete_json(prompt, schema) -> dict` and `ModelError`.
- `anthropic_client.py`: Haiku 5.5 implementation. The API key is read from the environment, never from code.
- `local_client.py`: client for Medici's own local gateway, behind the same protocol. Loopback addresses only.
- `openai_compatible_client.py`: one client for any service that accepts OpenAI-style chat completion requests. Takes a base URL, model name and key.
- `config.py`: `client_from_env(env=None) -> ModelClient` and the list of approved providers. Callers get their client here.
- `http.py`: the shared POST helper. It refuses redirects, skips proxies for loopback addresses, and keeps keys and response text out of errors.
- `fake.py`: deterministic fake for tests (returns queued responses, records prompts).
- Retry once on schema-invalid output, then raise `ModelError`. Never loop.

## Choosing the model

| Setting | Meaning |
|---|---|
| `MEDICI_MODEL_PROVIDER` | `anthropic` (default) or `local` |
| `MEDICI_MODEL` | Model name. Default `claude-haiku-5-5` for Anthropic; required for any other provider |
| `ANTHROPIC_API_KEY` | Key for Anthropic |
| `MEDICI_LOCAL_MODEL_API_KEY` | Key for the local model. Required; use any placeholder if the server checks none |
| `MEDICI_LOCAL_BASE_URL` | Optional. Default `http://127.0.0.1:11434/v1`; must be a loopback address |

`MEDICI_LOCAL_MODEL_URL` is separate: only `LocalModelClient.from_env` reads it, as a full endpoint URL.

Only two providers are approved: Anthropic, and a local model for synthetic tests. The owner must approve
a new provider before it is added to `APPROVED_PROVIDERS`. Each provider has its own key setting.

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
