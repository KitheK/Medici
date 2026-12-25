# 2026-12-25: people search, a clearer question

Follows `2026-12-25-people-search-2.md`. That change keeps people the model is unsure about. This one
is about the rest of the owner's second live test: 10 of 29 people were not named in their quote, and
for 4 postings nobody was proposed at all, 3 of which the owner had found by hand.

**What changed**

- The prompt says what to search for, which pages help, and what is kept as proof: the title and at
  most 150 characters, which is the API's limit. It asks for a result that shows the full name.
- Numbered, bold or table-like `PERSON` lines are read. Before, they were ignored without a word.
- Any status other than CURRENT or UNSURE rules a person out (review of pull request 210).
- `unreadable_answer` in the log tells "nobody found" from an answer in the wrong form.

The checks on evidence, similar company names and people who have left are unchanged.

**Not measured.** Only a live run can show the effect. Whether unread lines caused any of the 4 empty
postings is unknown, because the raw answers were not kept.

**Next.** The owner runs the same 10 postings again, and may choose to keep the raw answers on their own
computer. Those would also give the count needed to decide on titles of pages that are not quoted.
