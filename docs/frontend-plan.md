# Frontend overhaul: build plan

Status: agreed with the owner, 2026-12-24. Decided: company logos, a "Show more" button for the
role list, a much fuller profile, and closing PR 122 after taking what is still useful.

## What was asked, and what I found

| Ask | What happens today | Cause |
|---|---|---|
| Scroll from anywhere | On a computer, the wheel does nothing over the role list or the page. It works only over the top bar. Measured at 1440 and 1024 px with 300 demo roles; phones are fine | `.rail` and `main` in `web/styles/app.css` are set to scroll by themselves, but nothing limits their height, so there is nothing to scroll. `overscroll-behavior: contain` then stops the wheel reaching the page |
| Company logos | Two letters, such as "BA". No image is ever requested | `web/src/app/monogram.js` was written to draw letters only, because of the rule that the browser never fetches third-party pages. PR 122 has the styles for logo images but no code that loads any. Our sources also give no company website |
| Limit the job list | Every role is drawn: 300 roles make a page about 65,000 px tall | `draw()` in `web/src/listings/listings.js` has no limit |
| Full profile, with keys | "Your facts" holds contact details, employers, schools, projects and tools. Keys can only be set in the terminal before starting Medici | No settings screen, and nowhere to store a key |

## How it will work

**Scrolling.** The page itself scrolls, so the wheel works over the open role, the margins and the top
bar. The role list stays in view beside it and scrolls when the pointer is over it. At the end of the
list the wheel carries on to the page. Phones keep one column.

**Role list.** 15 roles at first, "Showing 15 of 300", and a "Show 15 more" button. Search, filters
and order cover all roles, not only those shown, and go back to the first 15. After "Show more",
keyboard focus moves to the first new role. Opening a role that is further down shows the list as far
as that role. Rows get shorter: logo, title, company, place, one line of tags, Save.

**Logos.** (Changed by the owner on 2026-12-29: no longer from Logo.dev.) Medici's own server reads the icon from the
company's own site, keeps the file on this computer for good and serves it to the page. While there is none, the
letters stay, on a colour made from the company's name.

1. **Which site**, best first:
   - for Greenhouse, Lever and Ashby, the site that the employer's own board links to. Then nothing else is tried: another
     address can be another company of the same name (a real "Kensington" was `kensingtontours.com`);
   - a short list of large employers in the code (`KNOWN`, such as Bank of Montreal and `bmo.com`);
   - the address found in a pasted job, then the site the posting is on, unless it is a known hiring site;
   - up to three addresses in the job's description, never social or hiring sites;
   - the company's name with `.com`, then `.ca`.

   An address that does not carry the company's name counts only when its home page names the company: in its title, its site
   name or its copyright line, or by initials when the address is those initials and was not guessed.
2. **Which icon.** The first that really measures 128 pixels, read from the image itself, or a plain SVG; else the largest of
   all these places, in this order: up to 3 icons the home page names (what it says about their size only decides the order), 2
   from its web app manifest, 2 logos from its structured data, `/apple-touch-icon.png` and `/favicon.ico`. At most 8 images
   for a site. A logo in structured data has to belong to an entry about the company itself, and to be about square (0.8 to
   1.25). The largest picture inside an ICO counts, because that is the one a browser shows. Any icon may be on another host,
   such as an image server, when the company's page names it (owner, 2026-12-30). PNG, JPEG, WebP, ICO or SVG up to 256 KB,
   judged by content. An SVG with scripts, animation, links or outside parts is refused, not repaired, and each logo is served
   so that nothing in it can run or load. `og:image` is not used: of the real pages looked at, none had a square one.
   The page never draws a picture larger than it is: a small one sits in the middle of a white badge.
   Bank of Montreal's logo comes with Medici (`BUILT_IN` in `src/medici/logos/folder.py`), because bmo.com does not answer
   programs. It was taken from the bank's own careers page.
3. **How often.** Once. "None" is remembered for 7 days, and a site that could not be reached is tried again after an hour. A logo that
   an earlier version kept, and that has under 128 pixels, is looked up again once; it stays until a larger one is there.
   The usual rules hold: robots.txt, public addresses only, one request a second for each site. Up to 6 sites are read at the
   same time.

- Google's icon address (`google.com/s2/favicons`) is not used: Google's robots.txt closes it to programs.
- `MEDICI_LOGOS=off` in the terminal turns logos off.
- `/api/logo?domain=` has the shape of the Cloudflare Worker the owner sketched, so one could take it over once Medici is
  hosted. It gives only what is kept here: if it fetched on request, any address could be tried out through Medici.

**From PR 122.** Its colours, fonts, giraffe logo and themes are already in the app. Three things are
still worth taking: the styles for a logo sitting over the letters until it loads (E15-3), the People
and Resume tabs on a phone, and "Paste a job" in an empty list (both E15-2). Left out on purpose: the
invented fit percentage, the fixed call script and outreach text, and private notes about people.

## The profile

"Your facts" becomes "Profile" at `#/profile`. Old `#/facts` links still work. A menu on the left (a
drop-down on a phone) opens one section at a time, each with its own Save button.

### Overview

- **Ready for:** three lines, each "Ready" or a list of what is missing, with a link to the field.

  | Line | Needs |
  |---|---|
  | Finding people | The keys of the services chosen for reading and for web search, and the opt-out key |
  | Writing emails | The key of the service chosen for writing, your name, one school or job, and one project, job point or tool |
  | Making a resume | The key of the service chosen for writing, your name, an email or phone, one school with a degree and dates, and one job or project with at least one point |

- **Counts:** schools, jobs, projects and tools. No percentages, as `web/DESIGN.md` requires.
- **Preview my resume:** a PDF of your facts exactly as entered, made on your computer with no model
  and no cost.

### Your sections

New fields are marked **new**. Everything entered today is kept as it is.

| Section | Fields | Where it is used |
|---|---|---|
| About you | Name, email, phone, up to 3 links, city (**new**) | Resume heading and email sign-off. Never sent to a model |
| Education | School, degree, place, start, end; "expected" end date, awards, relevant courses (**new**) | Resume, emails |
| Experience | Employer, title, place, start, end, points; type: internship, co-op, job or volunteer, and "I work here now" (**new**) | Resume, emails |
| Projects | Name, dates, tools, points; link (**new**) | Resume, emails. The link goes only on the resume |
| Skills | Tools and languages, now in groups: languages, frameworks, tools, other (**new**); certificates and spoken languages (**new**) | Resume, emails, the skills match on a role |

In every list you can add, remove, and move items up or down with buttons that work from the keyboard.
The order is the order on the resume. Removing an item offers Undo until you save. Each point shows
its length, and a hint when it is too long for one resume line or two.

**Every new field is a fact like the old ones.** The resume check must accept an award or a course you
entered and still refuse one you did not. That rule has tests before any screen uses the field.

### Preferences (new)

- Places, remote or not, and words to look for or hide in job titles. "Use my preferences" in the role
  list applies them; one click shows all roles again. They never delete or hide a role for good.
- How emails end, for example "Best," or "Thanks,".
- Theme: light, dark, or same as the computer.

Preferences stay on this computer. Medici does not ask about work permits, age, gender or any other
sensitive detail.

### Keys (new)

| Key | For | You can |
|---|---|---|
| Anthropic | Finding people, writing emails and resumes | Add, replace, test, remove |
| Opt-outs | Remembering who asked to be left out | Create once |

Each card says what the key is for, what works without it, where to get one, roughly what it costs,
and its state: not set, set here, set in the terminal, or refused at the last test.

- After saving, the page shows only the state. No part of a key is ever sent back to the browser,
  written to a log or an error, or kept in the browser.
- On Windows a key is encrypted for your Windows account (DPAPI, built in). Elsewhere it is a file
  only your account can read. It is never in the listings database, the repository or your download.
- A key set in the terminal still wins, and the page says so.
- A new key works at once, with no restart.
- "Test" asks the service whether it accepts the key. It sends no personal data and runs no model.
- The opt-out key can never be shown, replaced or removed here: losing it would make Medici forget
  every opt-out. If opt-outs exist but the key is gone, the page says so and does not offer a new one.
- This is for Medici on your own computer. Hosted accounts (E13-1) need their own design.

### Your data (new)

- **What is stored:** counts of facts, drafts, saved people, saved roles and keys, and how long each
  stays.
- **Download:** one JSON file with your facts, preferences, drafts and saved people. Never a key. The
  page warns that it holds other people's details.
- **Delete my facts:** the profile only.
- **Delete everything:** facts, preferences, drafts, saved people, keys and the marks in this browser.
  You type DELETE first. Opt-outs and their key stay, and the page says why.

### Fill from a resume (new, last)

Paste your resume's text and Medici sorts it into the sections. Before anything goes to the model it
removes your name, emails, phone numbers and links and shows you the exact text it will send. Every suggestion
starts unticked beside the line it came from; nothing is saved until you tick it. Medici refuses any
suggestion whose words are not in what you pasted. A PDF, Word, LaTeX or
text file can be used instead of pasting (`docs/resume-plan.md`).

### How it is stored

- New fields are optional keys in the existing `user_facts` row, so old facts load without a change.
- Preferences get their own one-row table. Keys are not in the database.
- Each save carries the version it started from. If another tab saved first, the page says so and
  keeps what you typed.

## Issues

| Issue | Builder | Work | Done when |
|---|---|---|---|
| **E15-1** Frame | Claude | Fix scrolling. Give the role list and the profile their own style files. Add the entry points the others fill in | A browser check scrolls from the list, page, margin and top bar at 1440, 1024 and 375 px |
| **E15-2** Role list | Claude | "Show more", shorter rows, phone tabs | 300 roles draw 15 rows; search covers all 300; works by keyboard and screen reader |
| **E15-3** Logos | Claude | Look up, check and serve logos | Only real images under a size limit are served; any failure shows letters; the browser contacts nobody else |
| **E15-4** Key store | Claude | Store, test, create and remove keys; everything that needs a key reads it here | Tests prove no answer, log, error or download holds a key |
| **E15-5** Profile data | Claude | New fields, resume rules for them, save by section, preferences, what is missing | Old facts load unchanged; an award you did not enter is refused in a resume |
| **E15-6** Profile screens | Claude | Overview, About you, Education, Experience, Projects, Skills | Every section saves alone, warns before losing changes, and works at 375 px |
| **E15-7** Settings screens | Claude | Preferences, Keys, Your data | Every key state is shown; a key never stays in the page after saving |
| **E15-8** Download, delete, preview | Claude | The three actions behind the screens | Delete everything keeps opt-outs; the preview uses no model |
| **E15-9** Fill from a resume | Claude | Paste, review, tick, save | Contact details never reach the model; words not in the paste are refused |
| **E15-10** Join and check | Claude | Connect the parts, whole-app browser test, privacy page and guides | Add a key in the page, then research a role without restarting |

Like every product issue these list the gates E0-1, E1-1 and E1-2, so the automatic queue will not
start them. Until the gates pass, each one is started by hand, as E7 to E14 were.

## Working in parallel

```
Step 1        Step 2: six at once, no shared files     Step 3, in order         Step 4

              Claude: E15-3 Logos
                      E15-4 Key store                  E15-8 Download, delete
E15-1 Frame ->        E15-5 Profile data         ->    E15-9 Fill from a    ->   E15-10 Join
                      E15-2 Role list                        resume               and check
                      E15-6 Profile screens
                      E15-7 Settings screens
```

- **E15-1 goes first and alone.** Today the screens share one 2,200-line style file, one router and
  one API file. Splitting them first is what lets six streams run without conflicts.
- **In step 2 no two issues may change the same file.** `files_allowed` in `issue_map.json` says who
  owns what, and CI refuses a PR that strays.
- **Screens do not wait for the server.** Both sides build to the answers below; screens use a fake.
- Each issue has its own branch and PR, reviewed by the tool that did not write it. E15-4 also gets a
  security review.

**Agreed answers**

```
GET    /api/logos/{id}            {"logo": "/api/logo?domain=...&v=..." or null, "size": pixels along the longer side, or null
                                  for a drawing, "looking": bool}. Never an error, because browsers write every 404 in their
                                  console. "looking": ask again a little later. "v" changes with the image
GET    /api/logo?domain=          the image, kept by the browser for 30 days, or 404. Never has anything fetched

GET    /api/keys                  {"keys": [Key, ...]}
PUT    /api/keys/{name}           {"value": "..."}  ->  {"key": Key}
POST   /api/keys/{name}/test      {"result": "accepted" | "refused" | "unreachable"}
POST   /api/keys/{name}/create    {"key": Key}      opt_outs only, once
POST   /api/keys/{name}/delete    {"key": Key}      not opt_outs
  name: anthropic | openai | gemini | opt_outs
  Key:  {"name", "state": "set" | "not_set" | "lost", "from": "medici" | "terminal" | null}

GET    /api/profile               {"version": 7, "about": {...}, "education": [...],
                                   "experience": [...], "projects": [...], "skills": {...},
                                   "preferences": {...}, "ready": [Ready, ...]}
PUT    /api/profile/{section}     {"version": 7, "value": ...}  ->  the whole profile
                                  409 "changed_elsewhere" when the version is old
  Ready: {"for": "people" | "emails" | "resume", "missing": [{"section", "field", "message"}]}

GET    /api/profile/preview.pdf   a PDF, or 409 with what is missing
GET    /api/data                  {"facts", "drafts", "saved_people", "keys", "opt_outs"}: counts
GET    /api/data/export           a JSON file
POST   /api/data/delete           {"what": "facts" | "everything"}  ->  {"deleted": true}
POST   /api/profile/suggest       {"text", "name", "send": false}  ->  {"will_send": "..."}, no model
                                  {"text": that text, "name", "send": true}  ->  {"suggestions":
                                  [{"section", "value", "from"}], "dropped": <count>}; refused if
                                  cleaning it again would change it. "value" is one item in the
                                  shape below. "dropped" counts the pieces left out
```

**The profile's shapes.** Every key is always present in an answer: `""`, `[]` or `false` when empty.

```
about        {"name", "email", "phone", "city": text, "links": [text]}
education    [{"name", "degree", "location", "start", "end": text, "expected": true|false,
               "awards": [text], "courses": [text]}]
experience   [{"name", "title", "location", "start", "end": text, "current": true|false,
               "kind": "" | "internship" | "co-op" | "job" | "volunteer", "bullets": [text]}]
projects     [{"name", "start", "end", "link": text, "tools": [text], "bullets": [text]}]
skills       {"languages", "frameworks", "tools", "other", "certificates", "spoken": [text]}
preferences  {"places": [text], "remote": "any" | "remote" | "on_site", "show_words": [text],
              "hide_words": [text], "sign_off": text, "theme": "light" | "dark" | "system"}
```

- `{section}` is one of these six names. A refused value answers 422 `invalid`, with `fields` keyed by
  path: `about.email`, `education.0.name`, `skills.languages`. `ready[].missing[].field` uses the same
  paths without the section: `email`, `0.degree`. An empty list is missing as `""`.
- The order of a list is the order on the resume. `current` true means `end` is empty.
- Tools saved before groups existed load as `other`.
- `version` is one whole number for everything in the answer, and any save raises it.

E15-10 removed `GET` and `PUT /api/facts`. Everything uses the profile.
