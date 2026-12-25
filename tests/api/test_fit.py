"""What fits a role: the answer agreed in docs/resume-plan.md."""

from __future__ import annotations

import pytest

from medici.api.demo import demo_stages

pytestmark = pytest.mark.integration

LEVELS = {"strong", "some", "none"}
JOB = {
    "company": "Oakmoss Labs",
    "title": "Backend intern",
    "url": "https://jobs.example.test/oakmoss/1",
    "locations": [],
    "text": "Python, SQL and Kubernetes. You will improve the events page of our site.",
}


def paste(client, **over):
    return client.post("/api/listings", {**JOB, **over}).json["listing"]["id"]


def test_the_answer_has_the_agreed_shape_and_the_profiles_order(client):
    reply = client.get(f"/api/listings/{paste(client)}/fit")
    assert reply.status == 200
    fit = reply.json
    assert set(fit) == {"basis", "asked", "items"}
    assert fit["basis"] == "description"
    assert fit["asked"] == [
        {"skill": "Python", "have": True},
        {"skill": "SQL", "have": True},
        {"skill": "Kubernetes", "have": False},
    ]
    profile = client.get("/api/profile").json
    sections = [
        (section, index, entry["name"], entry["courses" if section == "education" else "bullets"])
        for section in ("education", "experience", "projects")
        for index, entry in enumerate(profile[section])
    ]
    assert len(fit["items"]) == len(sections)
    for item, (section, index, name, points) in zip(fit["items"], sections, strict=True):
        assert set(item) == {"section", "index", "name", "level", "matched", "points"}
        assert (item["section"], item["index"], item["name"]) == (section, index, name)
        assert [point["index"] for point in item["points"]] == list(range(len(points)))
        for one in (item, *item["points"]):
            assert one["level"] in LEVELS
            assert (one["level"] == "none") == (one["matched"] == [])
        assert all(set(point) == {"index", "level", "matched"} for point in item["points"])


def test_a_role_with_no_description_says_that_only_its_title_was_compared(client):
    listing = paste(client, title="Python intern", text="")
    fit = client.get(f"/api/listings/{listing}/fit").json
    assert fit["basis"] == "title"
    assert fit["asked"] == [{"skill": "Python", "have": True}]


def test_an_empty_profile_asks_for_facts(start):
    client = start(demo_stages(delay=0, with_facts=False))
    reply = client.get(f"/api/listings/{paste(client)}/fit")
    assert (reply.status, reply.json["error"]["code"]) == (409, "facts_needed")


def test_a_role_that_is_gone_is_404_and_a_post_is_refused(client):
    assert client.get("/api/listings/99999/fit").status == 404
    assert client.post("/api/listings/1/fit").status == 405


@pytest.mark.privacy
def test_the_answer_never_holds_contact_details_or_preferences(client):
    about = client.get("/api/profile").json["about"]
    text = f"{about['name']} {about['email']} {about['phone']} {about['city']} zebra"
    preferences = client.get("/api/profile").json["preferences"] | {"show_words": ["zebra"]}
    version = client.get("/api/profile").json["version"]
    saved = client.put("/api/profile/preferences", {"version": version, "value": preferences})
    assert saved.status == 200
    reply = client.get(f"/api/listings/{paste(client, title='Clerk', text=text)}/fit")
    said = reply.body.decode().casefold()
    for word in ("rowan", "ellery", "555", "guelph", "zebra"):
        assert word not in said


def test_a_resume_that_is_too_long_names_points_to_leave_out_and_keeps_them_all(client):
    listing = paste(client)
    bullets = ["Used Python and SQL"] * 58 + ["Watered plants", "Moved chairs"]
    entry = {"employer": "Oakmoss", "title": "Helper", "dates": "2025", "bullets": bullets}
    draft = {"education": [], "experience": [entry], "projects": [], "skills": []}
    path = f"/api/listings/{listing}/drafts/resume"
    assert client.put(path, draft).status == 200
    error = client.get(f"/api/listings/{listing}/resume.pdf").json["error"]
    assert error["code"] == "too_long"
    assert [text.split(":")[0] for text in error["problems"][:2]] == [
        "Experience 1, Bullet 60",
        "Experience 1, Bullet 59",
    ]
    kept = client.get(f"/api/listings/{listing}").json["drafts"]["resume"]["content"]
    assert kept["experience"][0]["bullets"] == bullets
