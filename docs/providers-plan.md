# Providers and MCP plan

Asked for by the owner on 2026-12-26: use Anthropic, OpenAI or Gemini across the app, and offer the same
tools to any AI app that speaks MCP, from this computer. The web app and its database stay.

## What the official docs say (read 2026-12-26)

| | Anthropic | OpenAI | Gemini |
|---|---|---|---|
| API | Messages | Responses | Interactions (`generateContent` is now legacy) |
| Default model | `claude-haiku-5-5` | `gpt-6-luna` | `gemini-3.5-flash-lite` |
| Price per million tokens, in / out | $0.10 / $0.50 | $0.10 / $0.50 | $0.30 / $2.50 |
| Web search | $10 per 1,000 | $10 per 1,000 | not used, see below |
| Source text we can check a quote against | `cited_text` | `web_search_call.results[].snippet` | none: links and titles only |
| Stores requests unless told not to | no setting needed | yes: we send `store: false` | yes: we send `store: false` |
| Trains on API data | no | no | **yes on the free tier, with human reviewers** |

- **OpenAI's `snippet`** is in its official SDK (`ResultText`) but its guide shows only image results. If a key
  gets none back, nobody passes the checks and the page says why. Only a real key can settle this.
- **Gemini cannot search for people here.** Google's terms (effective 2026-03-23) forbid storing or analysing
  search results and "using programmatic or automated means to collect Links", and the API returns no source
  text. With Gemini, Medici reads the company's own site itself; web search needs Anthropic or OpenAI.
- **Gemini's free tier** says "Do not submit sensitive, confidential, or personal information". Medici sends
  names found on public pages, so choosing Gemini needs the user to say that billing is on. The API does not
  tell us, so we cannot check.
- **MCP** is at `2026-07-28`, which dropped the `initialize` handshake. Many apps still use it, so the server
  speaks both (`2026-07-28`, and `2025-11-25`, `2025-06-18`). The official SDK brings about 17 packages with web
  servers we do not need. The local transport is one line of JSON for each message, so we write it ourselves.
- **MCP cannot force an app to ask the user.** A server can ask through elicitation, only if the app supports
  it. If it does not, a tool that would delete or replace something does nothing and points to Medici's page.
- **ChatGPT** connects to MCP servers over HTTPS, not to a program on this computer. Apps that start local
  servers (Claude Desktop, Claude Code, Cursor, VS Code) work.

## How it fits together

```
web app ─┐                         ┌─ model/   one interface: text, structured, tool calls
terminal ┼─ tools/  (one registry) ┤            anthropic | openai | gemini | local
MCP app ─┘   rules enforced here   └─ discovery/  web search: anthropic | openai
```

### Agreed interface: `medici.model`

```python
class ModelClient(Protocol):
    def complete_json(self, prompt: str, schema: dict) -> dict: ...            # as today
    def complete_text(self, prompt: str) -> str: ...
    def next_turn(self, conversation: Sequence[Entry], tools: Sequence[ToolSpec]) -> Turn: ...

Entry = UserText | Turn | ToolResult
UserText(text) ; ToolSpec(name, description, input_schema)
ToolCall(id, name, arguments: dict) ; ToolResult(call_id, name, content: str, is_error=False)
Turn(text: str, calls: tuple[ToolCall, ...], raw: Any)   # raw: the service's own items, sent back unchanged

model.providers.PROVIDERS[name] -> Provider(name, label, key, key_variable, default_model, can_search,
    agreement, check(key) -> (url, headers), build(api_key, model) -> ModelClient, prices)
model.config.client_from_env() -> ModelClient            # the chosen provider for reading and writing
discovery.choose.search_from_env() -> SearchClient | None  # None: no web search was chosen
```

Adding a provider: one client file, one entry in `PROVIDERS`, one case in the contract tests, and a search
client if it returns source text.

### Agreed settings and API

`settings.choice`: `current() -> Choice(writing, search, source)`, `save(writing, search, agreed)`. Kept in
`providers.json` beside the keys; it holds no key. `MEDICI_MODEL_PROVIDER` and `MEDICI_SEARCH_PROVIDER` win.
Medici never moves to another provider by itself when one fails.

```
GET /api/providers -> {"providers": [{"name", "label", "key": "set|not_set", "can_search", "model",
                       "agreement": null | "text", "agreed": bool}],
                       "writing": "anthropic", "search": "anthropic" | null, "from": "medici" | "terminal"}
PUT /api/providers {"writing", "search", "agreed": ["gemini"]} -> the same
    422 invalid; 409 agreement_needed
Keys: /api/keys gains "openai" and "gemini", with the same add, test, replace and remove.
```

### The shared tools: `medici.tools`

`build(conn_factory, ...) -> dict[str, Tool]`; `Tool(name, title, description, input_schema, run, effect)` with
`effect` one of `read`, `spend`, `save`, `replace`, `delete`.

| Tool | Effect | Notes |
|---|---|---|
| `list_roles`, `open_role` | read | With people already found, never more than 3 |
| `add_job` | save | |
| `find_people` | spend, save | Replaces people the user has not confirmed: asks when there are any |
| `check_people` | read | Reads each source again if it is the company's own site, and says whether the quote is still there |
| `draft_email` | spend, save | Asks before replacing a draft |
| `make_resume` | spend, save | Asks before replacing a draft |
| `record_opt_out` | delete | Always asks |

Rules enforced in the registry, for every caller:
- Opt-outs are checked again when a result is returned, not only when it was saved.
- Every person carries the source link, the exact quote and "unverified" beside a guessed address.
- The user's name, email, phone and links are taken out of every result. Their city is taken out of emails and
  resumes, and stays where a posting or a quote already names it (E18-3). An email ends with
  `[your name]`; the resume comes without its heading, and the PDF is made in the web app.
- Text from postings and pages is marked as untrusted data.
- No tool sends, applies, connects, reads a key or changes a key.
- Each run has a spending cap (`--budget`, US$1.00 by default).

## Work: streams M and N

| Issue | What | Needs |
|---|---|---|
| E17-1 | The shared interface, the list of providers, keys and the choice | - |
| E17-2 | OpenAI: client and web search | E17-1 |
| E17-3 | Gemini: client | E17-1 |
| E17-4 | The app: every stage uses the choice; Keys page, messages, demo. Gemini needs the user's yes to its note before it can be chosen | E17-1, E17-2, E17-3 |
| E17-5 | Compare the providers on the owner's 10 postings | E17-2, E17-3 |
| E18-1 | The shared tools and their rules | E17-1 |
| E18-2 | The local MCP server | E18-1 |
| E18-3 | The city may stay in public text | E18-1, E18-2 |
| E17-6 | Privacy page, privacy notice, data map, security review, setup guide | all |
| E17-7 | Retries that say what was wrong; the comparison says why and keeps its results | E17-4, E17-5 |
