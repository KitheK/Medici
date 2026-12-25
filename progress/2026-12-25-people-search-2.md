# 2026-12-25: people search, second live test

**Result.** The owner ran the same 10 postings again after the first fix: a recruiter on 0 (1 before; the
owner found 5 by hand). 29 people were proposed and none could be suggested: 10 not named in the quote or
its title, 9 only because the model was unsure they still work there, 4 other company, 2 role, 2 address in
the quote, 1 left, 1 not a full name. For 4 postings nobody was proposed. So the first fix did not help live.

**What changed**

- "UNSURE" from the model alone no longer rules a person out. They are suggested with low confidence. A sign
  in a source, or a model that says "LEFT", still does.
- The titles of pages found but not quoted now count, under the same checks.
- The prompt says when to write CURRENT and UNSURE.

**Not measured.** The raw answers of both runs were not kept, so how many of the 29 this brings back is
unknown. The next run records them on the owner's computer, to measure later changes at no cost.
