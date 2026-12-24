# What Jobright and Simplify do, and what Medici takes from them

Read December 2026 from their public pages (simplify.jobs, jobright.ai and their help pages).
Both are large job-search products; Medici is one person's local tool, so the question for each
feature is whether it can be done honestly with the data Medici already has.

| Feature | Jobright | Simplify | In Medici |
| --- | --- | --- | --- |
| Fit for a job | "Match Score" from experience, skills, seniority, industry and years; the skills part shows where the background aligns and where a gap may be | Roles "matched to your experience" | **Taken, as a count.** "3 of 5 skills named in the posting are in your facts", with the matched and missing skills listed. No percentage and no prediction: only words found in the posting and in the profile. |
| Keyword gap | Orion lists "Potential Gaps" | Copilot shows keywords missing from the resume | **Taken.** Skills the posting names that your facts do not, with a link to your profile. Medici never adds them for you. |
| Save a job | Like icon | Bookmark from 50+ boards | Already there (the star). |
| Application tracker | Applied, Interviewing, Offer Received, Rejected, Archived; outside jobs can be added | Free tracker | **Taken.** An Applications page with Applied, Interviewing, Offer and Closed. Like every mark, it holds listing numbers only and leaves with the listing after 14 days. |
| Filters | Location, remote, job type, salary, experience level | Location, job type, experience level, category | **Partly taken.** Added "Posted within" and "Ending soon" order to the existing place, source and contacts filters. Salary and level are not in the sources Medici reads. |
| New-job signal | "Be an early applicant", personalised alerts | Recommendations | **Taken in part.** A "New" tag for roles posted in the last 2 days, and a count of roles added since your last visit. No push alerts: Medici runs on this computer. |
| People at the company | "Insider Connections" from LinkedIn, with outreach templates; emails are paid | No | Medici's core already: one suspected recruiter and two team members, each with where they were found, and email guesses labelled unverified. |
| Tailored resume | Job-specific resume, AI-guided editing | AI resume builder, ATS score | Already there: a one-page resume built only from your facts, editable in the browser. No ATS score, because there is no honest way to compute one. |
| Autofill, one-click apply, Autopilot | Autofill across major ATS | Copilot autofill; Autopilot applies for you on credits | **Left out.** Medici never applies or sends for you (`web/AGENTS.md`). |
| Chat copilot | Orion | No | Left out for now: it would need a model and an API key. |
| Visa sponsorship | H1B jobs page | No | Left out: a US concern, and not in the Canadian sources. |
