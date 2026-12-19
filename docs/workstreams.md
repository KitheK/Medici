# MVP workstreams

Target: 2026-12-19, 14:00 owner's time.

## The MVP

One command, run locally by one person, turns a job posting into:

- a card with at most one suspected recruiter and two team members, each with a source link and excerpt;
- an email-format guess labelled "unverified", or "no guess";
- a one-page resume PDF built only from the user's own facts.

It must work end to end on the fixture site and fixture postings with the fake model.

**Not in the MVP:** web screens, accounts, saved-network features, Postgres, batch runs, MCP.

**The human gates stay open.** E0-1, E1-1 and E1-2 are not passed by this work. Build on synthetic
fixtures only. Running Medici on real company pages waits for the owner.

## Streams

| Stream | Issues, in order | Folders it owns | Can start |
|---|---|---|---|
| A. People | E3-1, then E3-2 | `crawl`, `scoring` | Now |
| B. Email | E4-1, then E4-2 | `email` | Now |
| C. Model choice | E2-7 | `model` | Now |
| D. Privacy | E3-5, then E3-3 | `store`, `optout`, then `logging` and `tests/privacy` | Now; E3-3 after E3-2 merges |
| E. Resume PDF | E5-4 | `resume/compile`, `tests/resume` | Now |
| F. Command | E2-6, then E2-8 | `cli` | Now; E2-8 after A to E merge |

No two streams write to the same folder. Each issue gets its own branch, `claude/issue-<ID>`, and its
own PR into `setup/phase-0`.

## Interfaces agreed up front

Streams code against these before the other side exists. If one must change, say so in the PR
description and update this page in a separate PR.

```python
# A. medici.crawl.crawler: same-domain, allowlisted paths, through the Fetcher only
def crawl(start_url: str, fetcher: Fetcher, *, budget: int = 10) -> list[Page]: ...

# A. medici.scoring.score: drops suppressed people, then ranks, then caps at 1 + 2
@dataclass(frozen=True, slots=True)
class ScoredContact:
    contact: Contact
    label: Literal["recruiter", "team"]   # shown to the user as "suspected"
    confidence: Literal["high", "medium", "low"]

def choose_people(
    posting: Posting, contacts: Sequence[Contact], *, is_suppressed: Callable[[Contact], bool]
) -> list[ScoredContact]: ...

# B. medici.email: evidence comes only from pages already crawled
@dataclass(frozen=True, slots=True)
class EmailGuess:
    address: str
    label: Literal["unverified"]
    evidence_urls: tuple[str, ...]
    has_mx: bool | None                   # None when the lookup could not run

@dataclass(frozen=True, slots=True)
class NoGuess:
    reason: str

def guess_email(
    name: str, domain: str, pages: Sequence[Page], *, mx_lookup: Callable[[str], bool | None]
) -> EmailGuess | NoGuess: ...

# C. medici.model.config
def client_from_env(env: Mapping[str, str] | None = None) -> ModelClient: ...

# D. medici.optout.service: one person, every identifier known for them
@dataclass(frozen=True, slots=True)
class PersonKey:
    name: str | None = None
    company: str | None = None
    email: str | None = None
    profile_url: str | None = None

def opt_out_person(conn, person: PersonKey, *, key: bytes | None = None) -> None: ...
def is_person_suppressed(conn, person: PersonKey, *, key: bytes | None = None) -> bool: ...
# medici.store.contacts.save_contact gains required keyword arguments: owner_id, company

# E. medici.resume.compile.compiler
def compile_pdf(tex: str, *, timeout_s: float = 30.0) -> bytes: ...   # raises CompileError
```

The command joins these in E2-8. It is the only place that knows about every stage.

## Rules for every stream

- Read `AGENTS.md` and the folder's own `AGENTS.md` first. Write the failing test first.
- Run `make ci` before opening a PR, and only claim what it showed.
- Use `python3 tools/issue_map.py complete <ID>`; never edit `passes` by hand.
- Add no dependency without asking the owner.
- Do not weaken a privacy test, and do not touch another stream's folder.
- Do not merge. The owner decides when PRs merge.
