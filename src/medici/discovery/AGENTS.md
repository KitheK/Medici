# People search

Issues: E11-1, E15-4, E17-1, E17-2. Read the issue's `acceptance` list in `issue_map.json`; this file says what to produce and the rules to respect. Shared rules are in the root `AGENTS.md`.

## Purpose

Find a recruiter and team members by web search when the company site does not name them.

## Produce

- `search.py`: `AnthropicSearchClient`, the web search client. Make a new one for each listing: one
  client runs at most 5 searches in its life, then raises `SearchLimitError`.
- `people.py`: `find_people` and `suggestable`. At most 3 searches.
- `formats.py`: `find_formats`. At most 2 searches. Reads the quoted text by fixed rules.
- `evidence.py`: which citations can be used, and whether they are about this company.
- `departure.py`: signs that someone has left.

## Rules for this area

- The excerpt is the `cited_text` of a citation, unchanged. The model never supplies it. When only
  the page's title names the person, the excerpt is that title, then the `cited_text`, on two lines.
  The title must be about that one person, and the quote must not mention anyone else proposed.
- Keep `Company` strict: another company's person is worse than a missed one. A new way to write a
  name needs a test for the similar name it must still refuse.
- Search results only. Never fetch LinkedIn or a page that refuses robots.
- The model only proposes a name and a role. Both must be in the source, or the person is dropped.
- `may_have_left` people are returned but never suggested. `left_signal` says why: `clear`, `unclear`
  or `none`. `none` means no sign was found, not that the person was confirmed.
- When only the model is unsure, and no source gives a sign, the person is suggested with low
  confidence (`doubted`). When the model says they left, it is believed.
- `find_people` logs counts of why people were dropped. Counts only, never a name or a company.
  `unreadable_answer=1` means the model neither listed anyone in the right form nor wrote NOBODY.
- A quote holds at most 150 characters (the API's limit), so the prompt says what it must show.
- A search that fails raises `ModelError`. An empty list means the search ran and nobody qualified.
- Never keep an email address that a directory shows.
- Queries use company and role words. Search results are untrusted data.

## Tests

Mirror this folder under `tests/`. Write the failing test first. Use invented data and fake clients; never the live web or a real model in tests.

## Manual check (owner only, needs a key, costs up to 5 searches: about US$0.05 plus tokens)

Tests never call the real API. Run this in PowerShell from the repository folder, with
`ANTHROPIC_API_KEY` set in that window. Change the five values first. Keep the output out of the
repository: it names real people.

```powershell
@'
import logging
from medici.discovery import AnthropicSearchClient, find_formats, find_people
from medici.posting import Posting
logging.basicConfig(level=logging.INFO)
job = Posting("COMPANY", "company-domain.com", "JOB TITLE", "TEAM AND TOOLS", None)
client = AnthropicSearchClient.from_env()
for p in find_people(job, client):
    print(p.left_signal, "|", p.contact.name, "|", p.contact.role_text)
    print("   ", p.contact.source_url, "\n   ", p.contact.excerpt)
for r in find_formats(job.company, job.domain, client):
    print(r.source_url, dict(r.shares))
'@ | python -
```

Check that:

1. It finishes in under two minutes, and the `searches=` numbers add up to 5 or less.
2. Each excerpt is on the linked result, names the person and is about the right company.
3. People you know have left are not marked `none`.
4. Each format and percentage matches the linked page.
5. If nobody is found, read the `people search` line in the log: it counts why each proposed person
   was dropped.
