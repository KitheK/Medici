"""Invented job feeds in the shape each board documents."""

import html
import json
from datetime import UTC, datetime, timedelta

NOW = datetime(2026, 12, 21, 12, tzinfo=UTC)
GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true"
LEVER = "https://api.lever.co/v0/postings/{}?mode=json"
LEVER_EU = "https://api.eu.lever.co/v0/postings/{}?mode=json"
ASHBY = "https://api.ashbyhq.com/posting-api/job-board/{}"


def ago(days):
    return NOW - timedelta(days=days)


def greenhouse_job(n=1, days=1, **changes):
    return {
        "id": n,
        "title": f"Software Intern {n}",
        "absolute_url": f"https://job-boards.greenhouse.io/maple/jobs/{n}",
        "location": {"name": "Toronto, ON"},
        "first_published": ago(days).isoformat(),
        "updated_at": ago(0).isoformat(),
        "company_name": "Maple Labs",
        "content": html.escape("<p>Build &amp; test.</p><ul><li>Python</li></ul>"),
        "departments": [{"name": "Engineering"}],
    } | changes


def lever_job(n=1, days=1, **changes):
    return {
        "id": str(n),
        "text": f"Software Intern {n}",
        "hostedUrl": f"https://jobs.lever.co/birch/{n}",
        "applyUrl": f"https://jobs.lever.co/birch/{n}/apply",
        "categories": {"location": "Toronto", "allLocations": ["Toronto"], "team": "Platform"},
        "country": "CA",
        "createdAt": int(ago(days).timestamp() * 1000),
        "descriptionPlain": "Build things.",
        "lists": [{"text": "You have", "content": "<li>Python</li><li>Curiosity</li>"}],
        "additionalPlain": "Apply soon.",
    } | changes


def ashby_job(n=1, days=1, **changes):
    return {
        "title": f"Software Intern {n}",
        "jobUrl": f"https://jobs.ashbyhq.com/cedar/{n}",
        "location": "Toronto Headquarters",
        "secondaryLocations": [],
        "address": {"postalAddress": {"addressCountry": "Canada"}},
        "employmentType": "Intern",
        "isListed": True,
        "publishedAt": ago(days).isoformat(),
        "descriptionPlain": "Build things.",
        "department": "Engineering",
        "team": "Core",
    } | changes


def greenhouse(*jobs):
    return json.dumps({"jobs": jobs, "meta": {"total": len(jobs)}})


def lever(*jobs):
    return json.dumps(jobs)


def ashby(*jobs):
    return json.dumps({"apiVersion": "1", "jobs": jobs})
