# People search: fewer right people rejected (follow-up to E11-1)

**Why.** The owner's first real test (2026-12-24, 10 postings, web search only) found a suggestable
person for 1 posting. Checking the owner's own 37 quotes offline showed that the evidence checks
rejected 21 of them. The raw answers of the real run were not kept, so this is a likely cause of its
misses, not a proven one.

**What changed**

- A company is recognised by the ordinary ways of writing its name: a note in brackets (an acronym
  or a former name), other spacing, "Canada" after it, and a job title after it. "International" or
  "Group" may be left out only when the short name is also the company's domain.
- The title of a page about one person may name them. The excerpt then shows the title above the
  quote. It is refused if the title may name another employer, or if the quote names someone else,
  lists other people or holds an address.
- Three wrong matches from the second review are closed: a quote in which someone else works at the
  company, a company whose own name goes on after a job ("Larkspur Talent Acquisition Partners"),
  and a title that names both this company and another, which is now "unclear" and not suggested.
- `find_people` logs one line of counts saying why people were dropped. No names.

**Measured offline** on the owner's 37 quotes (kept out of the repository; counts only). The quotes
came without page titles, so the second row assumes that the title names the person.

| | Before | After |
|---|---|---|
| Quote alone | 16 | 17 |
| Title names the person | 16 | 29 |
| Title, and the company's domain is known | 16 | 34 |

These counts are from before the three wrong matches were closed; the quotes were not at hand to
measure again.

**Next.** The owner runs the same 10 postings again, then all 60 if it improves. Daily listings have
no company domain, which costs 5 of the 37.
