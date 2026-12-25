# Resume plan: Jake's layout, upload, and what fits a role

Asked for by the owner on 2026-12-25: resumes closer to Jake's, uploading a resume, and seeing which
parts of it are relevant.

## What was wrong

- Skills print as one list. Jake's groups them. The profile already holds the groups.
- A job prints the employer first in bold. Jake's prints the title first.
- Links print as plain text. Jake's underlines them, and they open.
- A resume can be pasted, not uploaded.
- A role page counts matching skills, but does not say which jobs, projects or points fit.

## What we build

| Issue | What | Approach, and what was turned down |
|---|---|---|
| **E5-7** | Jake's layout | Change the renderer and template. A draft's shape stays the same, so saved drafts still open. The groups come from the profile when the PDF is made. |
| **E5-9** | Upload | The file becomes text on this computer, then goes through the same steps as pasting. Sending the file itself to a model was turned down: it would carry the name and contact details. |
| **E5-8** | What fits a role | Compare words in code. It is free, instant and can show why. Asking a model was turned down: it costs money for each role and cannot be checked. |

They share few files, so all three run at once.

## Agreed API

```
POST /api/profile/read-file   the file's bytes, as application/octet-stream, at most 5 MB. No file name is sent.
     -> {"text": "...", "kind": "pdf" | "word" | "latex" | "text", "shortened": false}
     "text" has at most 10,000 characters; "shortened" says that the rest was left out.
     422 "unreadable" with a message to show: too big, locked, damaged, no text in it, not a kind we read.

GET  /api/listings/{id}/fit
     -> {"basis": "description" | "title",
         "asked": [{"skill": "Python", "have": true}],
         "items": [{"section": "education" | "experience" | "projects", "index": 0, "name": "...",
                    "level": "strong" | "some" | "none", "matched": ["Python"],
                    "points": [{"index": 0, "level": "...", "matched": ["..."]}]}]}
     409 "facts_needed" when the profile is empty. "index" is the place in the profile's own list.
     "points" are bullets, or courses for education. Items keep the profile's order.
```

## Rules

- The profile is the user's own. "None" means no words matched, never that something is bad. The page
  says that it is a word match and not a prediction.
- Nothing is hidden or removed for the user because it did not match.
- A missing skill is shown so that the user can decide. It never goes on a resume by itself.
