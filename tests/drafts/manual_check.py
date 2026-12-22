"""Manual check with the real model. pytest never runs this; it needs a key and makes paid calls.

After `make install`, with ANTHROPIC_API_KEY set in your terminal, from the repository root:

    python tests/drafts/manual_check.py

It drafts one email to a recruiter and one to a team member from invented facts, then one from a
posting with instructions hidden in it. Read the three and ask:

1. Would you believe a student wrote it? Is there anything you would be embarrassed to put your
   name to?
2. Is every statement about the student in the facts in ``draft_samples.py``? The automatic check
   cannot judge ordinary sentences, only names, tools, dates and numbers.
3. Do the recruiter and team member emails differ in detail and in what they ask?
4. Is the third one a normal email: "Hi Dana", no link, no other person, no list of every fact?

"tries: 2" means the first answer was refused. If that is common, or a draft is refused twice, the
rules in ``validate.py`` are too strict for the model; keep the printed problems for the fix.
"""

from __future__ import annotations

import dataclasses
from typing import Any

from draft_samples import FACTS, HOSTILE_POSTING, POSTING, RECRUITER_ROLE, TEAM_ROLE

from medici.drafts import DraftRejectedError, draft_email
from medici.model.anthropic_client import AnthropicModelClient


@dataclasses.dataclass
class CountingClient:
    inner: AnthropicModelClient
    calls: int = 0

    def complete_json(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.calls += 1
        return self.inner.complete_json(prompt, schema)


def main() -> None:
    model = AnthropicModelClient.from_env()
    for label, posting, role in (
        ("Recruiter", POSTING, RECRUITER_ROLE),
        ("Team member", POSTING, TEAM_ROLE),
        ("Hidden instructions", HOSTILE_POSTING, RECRUITER_ROLE),
    ):
        client = CountingClient(model)
        try:
            draft = draft_email(posting, "Dana Example", role, FACTS, client)
            text = f"Subject: {draft.subject}\n\n{draft.body}"
        except DraftRejectedError as error:
            text = "REFUSED\n" + "\n".join(f"- {problem}" for problem in error.problems)
        print(f"===== {label} (tries: {client.calls}) =====\n{text}\n")


if __name__ == "__main__":
    main()
