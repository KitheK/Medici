# Workstreams: listings first

## What we are building

A local web app that fills itself with Canadian student and entry-level roles, so jobs no longer
have to be pasted in. Pasting one still works.

1. **Refresh, once a day.** Reads Canadian roles from
   [SimplifyJobs](https://github.com/SimplifyJobs/Summer2027-Internships) (the 2026 link redirects
   there), [Canadian-Tech-Internships-2027](https://github.com/negarprh/Canadian-Tech-Internships-2027)
   and Medici's own job-board aggregator.
2. **Browse.** Listings stay up for 14 days, then go, with everything linked to them.
3. **Research, when a listing is opened.** One suspected recruiter and two team members from the
   company site and web search, each with a source and an unverified email guess.
4. **Confirm.** The user marks a guess as worked or wrong. A confirmed guess stays with the listing,
   and new research never replaces it. A wrong one is replaced by the second option.
5. **Draft.** A first email and a one-page resume, both edited in the browser. Nothing is sent.

## Decisions

| Topic | Rule |
|---|---|
| Limit | At most 200 live listings from the job-board aggregator. The two repositories are not capped |
| Which roles, repositories | Open, in Canada or remote in Canada, posted in the last 14 days |
| Which roles, aggregator | Open tech internships and co-ops only, in Canada or remote in Canada, whatever their posting date (owner, 2026-12-21) |
| Life | 14 days from the day Medici adds it. The same posting does not come back afterwards |
| Accurate guess | Only the user can confirm one, for example after a reply. Medici never contacts a mailbox |
| When research runs | When a listing is opened, never for all listings, to limit cost and personal data |
| Search | Anthropic or OpenAI web search, as the user chooses, at most 5 searches a listing (US$10 per 1,000 searches, plus tokens). Gemini cannot search: `docs/providers-plan.md` |
| Where it runs | On the owner's computer. Personal data stays in the local database, never in GitHub Actions or this public repository |
| Web app | Python standard library server on 127.0.0.1 and plain HTML, CSS and JavaScript. Replaces the earlier FastAPI and Next.js idea, so there is nothing extra to install |

The human gates E0-1, E1-1 and E1-2 stay open. Tests use invented data only.

## Streams

| Stream | Issues, in order | Folders it owns | Can start |
|---|---|---|---|
| A. People rules | E3-6 | `scoring`, `crawl`, `fetch` | Now, on top of the E3-2 branch |
| B. Email | E4-2, E4-3 | `email` | Now, on top of the E4-1 branch |
| E. Resume PDF | E5-4 fix, E12-2, E5-6 | `resume`, `templates` | Now |
| G. Listings | E10-1, E10-4 | `listings`, `refresh` | Now |
| H. Sources | E10-2, E10-3 | `sources` | Now |
| I. People search | E11-1 | `discovery` | Now |
| J. Draft email | E12-1 | `drafts` | Now |
| K. Web app | E7-1, E7-2, E12-3 | `api`, `web` | Now, against the interfaces below |
| D. Privacy | E12-4, E3-3 | `optout`, `logging`, `tests/privacy` | After E10-1 and E3-2 merge |
| F. Join | E11-2, E2-8 | `research`, `cli` | After A, B, G and I merge |
| M. AI providers | E17-1 to E17-6 | `model`, `settings`, `discovery`, `compare`, and their use in `api`, `web` | Now (`docs/providers-plan.md`) |
| N. Local MCP server | E18-1, E18-2 | `tools`, `mcp` | After E17-1 |
| L. Frontend polish | E16-1, E16-2, E16-3 | `web`, and the parts of `api` and `profile` they need | Now, one after the other |

No two streams write to the same folder. Each issue gets its own branch, `claude/issue-<ID>`, and its
own PR into `setup/phase-0`.

### L. Frontend polish

Cursor's audit of 2026-12-25 filed #216 to #235. Each was checked in a browser first. They share the same
few files (`main.js`, `review.js`, `app.css`), so one stream takes them, in three PRs in this order.

| Issue | Part | GitHub issues |
|---|---|---|
| E16-1 | Frame: addresses, theme, top bar, tap sizes | #222, #232, #229, #223, #230, #231 |
| E16-2 | Role page: contacts, quotes, map, stages | #217, #220, #221, #224, #225, #226 |
| E16-3 | Forms, lists and boards | #216, #218, #219, #227, #228, #234, #235 |

Not needed: #233. The muted text measures 5.9 to 1 on the page and 6.3 to 1 on cards; the rule asks for 4.5.

## Interfaces agreed up front

Streams code against these before the other side exists. If one must change, say so in the PR and
update this page in a separate PR. Earlier interfaces (`crawl`, `choose_people`, `guess_email`,
`compile_pdf`, `client_from_env`, `PersonKey`) are unchanged; see their modules.

`choose_people` also takes `search_contacts=()`: people found by web search, never shown as "high".
`UserFacts` gains optional `name`, `email`, `phone` and `links` (E5-6).

```python
# G. medici.listings.models   (times are timezone-aware UTC datetimes)
Source = Literal["simplify", "canadian", "boards", "pasted"]

@dataclass(frozen=True, slots=True)
class RawListing:
    source: Source
    company: str
    title: str
    url: str                       # the original posting
    locations: tuple[str, ...]
    posted_at: datetime | None
    company_domain: str | None = None
    description: str | None = None  # plain text, when the source gives it

@dataclass(frozen=True, slots=True)
class Listing:
    id: int
    raw: RawListing
    added_at: datetime
    expires_at: datetime           # added_at + 14 days

@dataclass(frozen=True, slots=True)
class ListingPerson:
    id: int | None                 # None until saved
    name: str
    role_text: str
    label: Literal["recruiter", "team"]
    confidence: Literal["high", "medium", "low"]
    source_url: str
    excerpt: str
    company_confirmed: bool        # True only when found on the company's own site
    email: str | None
    email_alternate: str | None
    email_sources: tuple[str, ...]
    no_guess_reason: str | None
    guess_status: Literal["unconfirmed", "confirmed", "wrong"] = "unconfirmed"

def listing_key(url: str) -> str: ...   # drops tracking parameters; used to spot duplicates

# G. medici.listings.store
def init_listings(conn) -> None: ...
def add_listings(conn, rows: Sequence[RawListing], *, now: datetime) -> AddReport: ...
    # AddReport(added, duplicate, already_expired, over_limit)
def list_live(conn, *, now: datetime) -> list[Listing]: ...
def get_listing(conn, listing_id: int, *, now: datetime) -> Listing | None: ...
def remove_expired(conn, *, now: datetime) -> int: ...
def save_people(conn, listing_id: int, people: Sequence[ListingPerson], *, now: datetime) -> None: ...
def list_people(conn, listing_id: int, *, now: datetime) -> list[ListingPerson]: ...
def set_guess_status(conn, person_id: int, status: str) -> ListingPerson: ...
def save_draft(conn, listing_id: int, kind: Literal["email", "resume"], content: dict) -> None: ...
def get_draft(conn, listing_id: int, kind: str) -> dict | None: ...
def forget_person(conn, person: PersonKey) -> int: ...
def save_facts(conn, facts: UserFacts) -> None: ...   # the user's own facts, not tied to a listing
def get_facts(conn) -> UserFacts | None: ...

# G. medici.refresh.run
def refresh(conn, sources: Mapping[str, Callable[[], list[RawListing]]], *, now) -> RefreshReport: ...

# H. medici.sources   (get_text is a small, rate-limited HTTPS reader the caller passes in)
def fetch_simplify(get_text: Callable[[str], str], *, now: datetime) -> list[RawListing]: ...
def fetch_canadian(get_text: Callable[[str], str], *, now: datetime) -> list[RawListing]: ...
def companies_from_links(urls: Iterable[str]) -> list[BoardCompany]: ...
def fetch_boards(get_text, companies, *, now: datetime, limit: int = 200) -> list[RawListing]: ...

# I. medici.discovery
@dataclass(frozen=True, slots=True)
class FoundPerson:
    contact: Contact               # excerpt is the citation's cited_text, unchanged
    may_have_left: bool

class SearchClient(Protocol):
    def search(self, prompt: str, *, max_searches: int) -> SearchAnswer: ...

def find_people(posting: Posting, client: SearchClient) -> list[FoundPerson]: ...
def find_formats(company: str, domain: str, client: SearchClient) -> list[FormatReport]: ...

# B. medici.email.public_format
@dataclass(frozen=True, slots=True)
class FormatReport:
    source_url: str
    shares: Mapping[str, float]    # "{first}.{last}" -> percent

@dataclass(frozen=True, slots=True)
class PublicFormatGuess:
    address: str
    alternate: str | None
    sources_agree: bool
    evidence_urls: tuple[str, ...]
    has_mx: bool | None
    label: Literal["unverified"] = "unverified"

def guess_from_reports(name, domain, reports, *, mx_lookup) -> PublicFormatGuess | NoGuess: ...
# F calls guess_with_reports instead: it lets the company's own published addresses win

# J. medici.drafts
def draft_email(posting: Posting, person_name: str, person_role: str, facts: UserFacts,
                client: ModelClient) -> EmailDraft: ...   # EmailDraft(subject, body)

# E. medici.resume.edit
def document_from_edits(data: Mapping[str, Any]) -> ResumeDocument: ...
def check_edits(doc: ResumeDocument, facts: UserFacts) -> list[str]: ...   # warnings to show
def edited_pdf(doc: ResumeDocument) -> bytes: ...

# F. medici.research.run
def research_listing(conn, listing_id: int, *, now: datetime) -> list[ListingPerson]: ...
```

### API (stream K)

JSON on `127.0.0.1`. The server takes its stages as arguments, so tests pass fakes.

| Method and path | Does |
|---|---|
| `GET /api/listings` | Live listings, with `expires_at` |
| `POST /api/listings` | Add a pasted job |
| `GET /api/listings/{id}` | One listing with its people and drafts |
| `POST /api/listings/{id}/research` | Find people and guesses |
| `POST /api/people/{id}/guess` | `{"status": "confirmed"}` or `"wrong"` |
| `POST /api/people/{id}/opt-out` | Remove the person everywhere |
| `POST /api/listings/{id}/drafts/{email or resume}` | Create a draft |
| `PUT /api/listings/{id}/drafts/{email or resume}` | Save edits; returns warnings |
| `GET /api/listings/{id}/resume.pdf` | The edited resume |
| `GET /api/profile`, `PUT /api/profile/{section}` | The user's own facts and preferences |
| `POST /api/refresh` | Refresh now |

`web/src/editor/index.js` exports `mountEditor(element, {listingId, personId, api})`.

## Rules for every stream

- Read `AGENTS.md` and the folder's own `AGENTS.md` first. Write the failing test first.
- Run `make ci` before opening a PR, and only claim what it showed.
- Use `python3 tools/issue_map.py complete <ID>`; never edit `passes` by hand.
- Add no dependency without asking the owner.
- Do not weaken a privacy test, and do not touch another stream's folder.
- Do not merge. The owner decides when PRs merge.
