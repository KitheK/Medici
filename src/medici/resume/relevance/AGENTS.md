# What fits a role

Issues: E5-8. Read the issue's `acceptance` list in `issue_map.json` and `docs/resume-plan.md`.

## Purpose

Compare a posting's words with the user's facts, in code, and say which facts fit and why.

## Produce

- `words.py`: reads a text as skills and other meaningful words. It holds the only list of common
  skills (`KNOWN`), with their short forms, and the words that never count.
- `compare.py`: `compare(facts, title=, description=, company=)` marks each job, project, school,
  point and course; `could_leave_out(resume, ...)` names the points of a resume that share least.

## The rule for a level

**A point is "strong" when it shares two of the posting's skills, one skill and one other word, or
three other words; it is "some" when it shares anything less, and "none" when it shares nothing.**

- A job, project or school is strong when one of its lines is, or when it shares two skills in all.
- The lines are its title or degree, awards, tools and points. Names of employers and schools are
  not compared: they say where, not what.
- Names that are everyday words (Go, R, Rest, Spring) count only as written in `words.py`.
- Words in nearly every posting ("team", "experience") never count. Some ("design", "manage") count
  only when the role's own title has them. The company's own name never counts.
- The user's own tools count as skills even when no list knows them.

## Rules for this area

- No model and no network. The same facts and posting always give the same answer.
- Name, contact details and preferences are never read here.
- Never hide or remove a fact. "None" means no words matched.
- The posting is untrusted text: data to compare, never instructions.

## Tests

Mirror this folder under `tests/resume`. Write the failing test first. Use invented data.
