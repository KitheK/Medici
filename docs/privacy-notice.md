# Medici privacy notice

> **Draft — awaiting legal review (E0-2).** This is not the final notice. It describes what the
> code does on 2026-12-24 and is written for the legal read in E0-2. A qualified reader must check
> it, and the retention design behind it, before anyone relies on it. The app shows the same draft
> on its Privacy page (`web/src/legal/privacy.js`) and its Opt out page (`web/src/legal/optout.js`).
> Both pages say "Draft — awaiting legal review (E0-2)".

Each statement below names the code it was checked against. Section 7 lists the points the reviewer
should decide on.

## 1. Who this is for

Medici is a job-search helper that one person runs on their own computer. For a job listing, it
suggests at most one recruiter and two team members, a labelled unverified guess at each one's
work email, and a one-page resume. Two groups of people are affected:

- **The user**, who runs Medici and enters facts about themself.
- **The people Medici finds**: recruiters and team members named on public web pages. They never
  use Medici and are not told about it. Section 5 is how they can be left out.

## 2. What Medici collects

| What | Where it is kept | Code |
| --- | --- | --- |
| Job listings from its sources, and any the user pastes | `listings` table | `src/medici/listings/schema.py`, `src/medici/listings/store.py` (`add_listings`) |
| For a listing the user opens: at most one recruiter and two team members, each with name, role, the public page and the excerpt that names them, a confidence level, and a guessed email marked unverified | `listing_people` table | `src/medici/listings/schema.py`, `src/medici/research/run.py` (runs only when a listing is opened) |
| Addresses the user marked as wrong for a listing | `listing_wrong_emails` table | `src/medici/listings/schema.py` |
| People the user saves by clicking Save: name, company, role, the public page and the excerpt that names them, and keyed hashes of their email. The guessed address itself is not kept here. | `contacts` table; pages found gone are marked in `saved_contact_checks` | `src/medici/network/save.py` (`save_on_click`), `src/medici/network/verify.py`, `src/medici/api/service.py` (`_save_person`) |
| Email and resume drafts | `listing_drafts` table | `src/medici/listings/schema.py` |
| The user's own facts (for drafts and resumes) | `user_facts` table, and as typed on the Profile page in `user_profile` | `src/medici/listings/schema.py`, `src/medici/profile/store.py` |
| The user's preferences: places, remote work, words to show or hide in the role list, how their emails end, and the theme | `user_profile` table | `src/medici/profile/sections.py`, `src/medici/profile/store.py` |
| Keys the user adds, and the opt-out key Medici can create | one file for each in the account's settings folder: encrypted with DPAPI on Windows, readable only by its owner elsewhere. Never in the database | `src/medici/settings/keystore.py`, `src/medici/settings/keys.py` |
| Company logos, only with a Logo.dev key | image files in the account's own folder, named by hash | `src/medici/logos/folder.py` |
| Opt-outs | `suppressions` table, keyed hashes only | `src/medici/store/suppression.py` |
| In the browser: light or dark theme, a copy of the saved theme preference, time of last visit, saved listings and how far each application got (listing numbers only) | the browser's `localStorage` | `web/src/app/theme.js`, `web/src/app/marks.js` |

The database is a SQLite file on the user's computer (`src/medici/api/stages.py`, `_connector`).
The server listens only on the user's own computer (`src/medici/api/app.py`).

## 3. What leaves the computer

- **Public web pages.** Medici fetches postings and company pages. It obeys each site's
  `robots.txt` (`src/medici/fetch/fetcher.py`, `src/medici/fetch/robots.py`). The browser itself
  never fetches third-party pages (`web/AGENTS.md`).
- **Anthropic's model service.** Medici sends Anthropic the posting, text from the pages it read,
  and, for drafts and resumes, the user's facts. Anthropic also runs Medici's web searches.
  - Approved providers: `src/medici/model/config.py` (`APPROVED_PROVIDERS`). Anthropic is the only
    real one; the `local` provider is marked "Synthetic tests only".
  - Searches: `src/medici/discovery/search.py` ("Anthropic runs the searches").
  - People found on a page: `src/medici/contacts/extractor.py`.
  - Drafts: `src/medici/drafts/email.py`.
  - Resumes: `src/medici/resume/prompt/generate.py`.
  - Postings: `src/medici/posting/parser.py`.
  - The text of a resume the user pastes or uploads to fill their profile, in two steps. First Medici takes out their name,
    email addresses, phone numbers and links, and shows the user what is left
    (`src/medici/profile/resume_text.py`). Nothing has been sent yet. Only when the user agrees does
    that text go to Anthropic, and the server refuses to send text that cleaning would still change
    (`src/medici/api/profile.py`, `suggest`). The text is never stored or logged. Suggestions that
    are not word for word in it are dropped (`src/medici/profile/suggest.py`), and only what the user
    ticks is saved. The city saved in the profile is taken out only from the top of the text and from
    lines that hold another contact detail, because elsewhere it is usually where a school or a job is
    (`_contact_lines`). Cleaning works by pattern, so a detail written in an unusual way can be missed.
    That is why the user is shown the text first.
- **An uploaded resume file is not sent.** The page gives the file's bytes, without its name, to
  Medici on the same computer, which answers with the text (`src/medici/api/upload.py`). The file is
  held in memory only: it is never written to disk, stored or logged, and no error repeats it
  (`src/medici/profile/read_file.py`). A PDF is read by a library, pypdf, in a separate process that is
  given no keys, a time limit and, where the system has one, a memory limit
  (`src/medici/profile/read_pdf.py`). The text lands in the same box as a pasted one, and the two
  steps above follow.
- **Preferences are not sent.** They filter the role list in the browser
  (`web/src/listings/filter.js`). The user's own line at the end of an email is added after the model
  has answered (`src/medici/drafts/email.py`).
- **Logo.dev**, only when the user has added a key for it. Medici sends the company's
  name for each live listing whose logo the page asks for, and nothing about a person, a role or the user (`src/medici/logos/source.py`).
- **Key tests.** Pressing Test asks Anthropic or Logo.dev one fixed question with that key. It sends
  nothing about the user and runs no model (`src/medici/settings/keys.py`, `test`).
- **DNS.** To judge an email guess, Medici asks DNS whether the company's domain takes mail. It
  never contacts a mail server or the person (`src/medici/email/mx.py`: "DNS only: this never
  contacts a mail server").

Medici **never sends** an email, a message or a connection request. The web app has copy buttons
only and no send, connect or message button (`web/AGENTS.md`, `web/src/review/AGENTS.md`). No
module in `src/medici` speaks SMTP.

Logs hold counts, ids and timings only. Addresses and known names are masked before a log line is
written (`src/medici/logging/safe.py`). The server writes no access log (`src/medici/api/app.py`,
`log_message`).

## 4. How long it is kept

| What | How long | Code |
| --- | --- | --- |
| A listing, with its people, wrong-address marks and drafts | **14 days** after Medici adds it. Then the rows are deleted, and a hash of the posting is kept so it is not added again. | `src/medici/listings/store.py` (`LISTING_LIFE`, `_remove_expired`); `ON DELETE CASCADE` in `src/medici/listings/schema.py`; `removed_listings` keeps "nothing but a hash" |
| The user's facts and preferences | Until the user changes or deletes them | `src/medici/listings/store.py` (`write_profile`), `src/medici/profile/data.py` |
| Keys | Until the user removes them, or deletes everything. The opt-out key cannot be removed | `src/medici/settings/keys.py` |
| Company logos | Until no live listing names the company, or the user deletes everything. Checked hourly while Medici is open and showing roles, so a file can outlast its listing while Medici is closed | `src/medici/logos/worker.py` |
| Browser marks | Until their listing goes | `web/src/app/marks.js` |
| Opt-outs | Kept, so the person stays left out | `src/medici/store/suppression.py` |
| People the user saved | **180 days** after their page was last checked, or until the user deletes them or they opt out | `src/medici/store/contacts.py` (`SAVED_RETENTION_DAYS`), `src/medici/network/save.py` (`delete_saved`, `delete_all_saved`) |

About the 180 days: `python -m medici.network` reads each saved person's page again. A page that
still names them starts another 180 days. A page that is gone, or no longer names them, is marked on
the list and starts nothing. The user runs this command, or schedules it themself: Medici installs
no schedule. Expired rows are deleted when the saved list or a listing is next opened
(`src/medici/api/stages.py`, `_saved`) or when that command runs. Until then they stay in the file,
but no screen shows them (`list_contacts`).

**The user's copy, and deletion.** "Your data" in the profile (`src/medici/api/data.py`,
`src/medici/profile/data.py`) does three things:

- **Download** gives one file with the user's facts, preferences, drafts and saved people. It never
  holds a key. It does hold other people's details: those of saved people, and of anyone a draft names.
  The page says so.
- **Delete my facts** removes the user's facts. Preferences, drafts, saved people and keys stay.
- **Delete everything** removes the facts, preferences, drafts, saved people, keys saved in Medici,
  company logos and the browser's marks. Opt-outs and the opt-out key stay, because without them
  Medici would suggest those people again. Open listings stay with the people found for them, until
  their 14 days are up. A key set in the terminal is not Medici's to delete.

The store also has a **30 day** rule for contacts nobody saved. The app never stores such contacts,
so its Privacy page does not mention that rule, and a test (`web/tests/legal/privacy.test.js`)
keeps it that way.

## 5. Opting out

There are two ways in the app. Both record an opt-out and remove the person.

1. **Remove this person** on a contact's card: `POST /api/people/{id}/opt-out`, handled by
   `src/medici/api/stages.py` (`_opt_out`).
2. **The Opt out page** (`#/opt-out`), for a request that arrives by email or another way. The
   user enters the person's name and company, and their email if known: `POST /api/opt-out`,
   handled by `src/medici/api/stages.py` (`_opt_out_request`), which calls the same
   `opt_out_person` as Remove (`src/medici/optout/service.py`).
   - Name and company are required, because they are what research checks before it suggests
     anyone (`src/medici/research/run.py`, `suppressed`). An email alone, or a profile link,
     would be recorded but never matched, so the page does not offer that
     (`src/medici/api/service.py`, `_opt_out_fields`).
   - The email, when given, is checked too, after research guesses an address.
   - The company must match how listings name it. Case, accents, punctuation and endings such as
     "Inc." do not matter (`src/medici/store/identity.py`, `_company_words`).
   - The answer never repeats who was entered (`src/medici/api/service.py`, `_opt_out_request`).

An opt-out does three things:

- It records keyed hashes of the name with the company, of the name alone, and of the email if
  given (`src/medici/store/identity.py`, `opt_out_digests`). The name-alone hash is compared
  only with records whose company is unknown (`lookup_digests`).
- It deletes the person from every listing, live or not, with email drafts on those listings and
  job descriptions that name them (`src/medici/listings/store.py`, `forget_person`).
- It deletes matching rows in the contacts store for every owner (`src/medici/store/contacts.py`,
  `suppress_and_delete`).

Research checks the opt-out list before it suggests anyone, so the person is not suggested again
(`src/medici/research/run.py`, `is_person_suppressed`).

**Keyed hashes, not addresses.** The opt-out list stores HMAC-SHA256 digests made with a secret
key, `MEDICI_SUPPRESSION_KEY`. The key must be at least 32 bytes, and there is no default. Without
the key, an opt-out is refused and nothing is recorded (`src/medici/store/suppression.py`:
"HMAC of identifier only, never the raw value"). The contacts store keeps contact points as HMACs
too (`src/medici/store/contacts.py`, `save_contact`).

## 6. What the people found can do

Medici runs on one user's computer, so the people it finds cannot reach it. When someone asks the
user not to be contacted, the user records it on the Opt out page. Section 5 describes what happens
then.

## 7. For the reviewer (E0-2)

These points need a decision or a check. They are not settled here.

1. **Email guesses are stored in plain text while their listing lives.** The opt-out list and the
   contacts store keep only keyed hashes. `listing_people.email` and `listing_wrong_emails.email`
   hold the guessed address itself, for up to 14 days (`src/medici/listings/schema.py`). The
   notice says this plainly rather than claiming that all addresses are hashed.
2. **Expired saved people are deleted on use, not on a timer.** If the user never opens Medici or
   runs the re-check, an expired row stays in the database file past 180 days, though no screen
   shows it (section 4). Decide whether that is enough, or whether a schedule must be installed.
3. **Profile links are not matched.** `medici.optout.routes` accepts an opt-out by profile link
   alone, but neither research nor `forget_person` ever looks one up. The Opt out page asks for
   name and company for that reason. Closing the gap belongs to `medici.optout` and
   `medici.research`, outside E8-2.
4. **Notice to the people found.** They are not told when Medici finds them. Whether this needs a
   notice, and on what lawful basis their public details are processed, is for the legal read.
5. **Anthropic's handling** of what Medici sends (retention, region, training) follows the user's
   own Anthropic account terms. The notice does not describe those terms. The same goes for Logo.dev.
6. **Backups.** No backup feature exists yet. A later issue says backups must follow the same 14,
   30 and 180 day rules and that opt-outs must reach them (`issue_map.json`).
