"""The payload shapes the browser relies on. Changing one needs a change in web/ too."""

from __future__ import annotations

from datetime import datetime

import pytest

from medici.api.demo import demo_stages

pytestmark = pytest.mark.integration

LISTING_KEYS = {
    "id",
    "source",
    "company",
    "title",
    "url",
    "locations",
    "posted_at",
    "added_at",
    "expires_at",
    "days_left",
    "contact_count",
}
PERSON_KEYS = {
    "id",
    "name",
    "role_text",
    "label",
    "confidence",
    "source_url",
    "excerpt",
    "company_confirmed",
    "email",
    "email_alternate",
    "email_label",
    "email_sources",
    "email_sources_agree",
    "no_guess_reason",
    "guess_status",
    "saved",
}
RESUME = {
    "education": [{"school": "Fernhill College", "degree": "BSc", "dates": "2023 -- 2027"}],
    "experience": [
        {
            "employer": "Oakmoss Labs",
            "title": "Developer intern",
            "dates": "2025",
            "bullets": ["Built a tool"],
        }
    ],
    "skills": ["Python"],
    "projects": [],
}
RESUME_KEYS = {
    "education",
    "experience",
    "skills",
    "projects",
    "certificates",
    "spoken_languages",
}


def test_listings_payload(client):
    data = client.get("/api/listings").json
    assert set(data) == {"listings", "refresh"}
    assert data["listings"]
    for row in data["listings"]:
        assert set(row) == LISTING_KEYS
        assert row["source"] in {"simplify", "canadian", "boards", "pasted"}
        assert datetime.fromisoformat(row["expires_at"]).utcoffset() is not None
        assert 0 <= row["days_left"] <= 14
    assert set(data["refresh"]) == {"running", "last_run_at", "added", "removed", "failed"}


def test_one_listing_payload(client, researched):
    data = client.get(f"/api/listings/{researched['listing']['id']}").json
    assert set(data) == {"listing", "people", "drafts", "researching"}
    assert set(data["listing"]) == LISTING_KEYS | {"description", "description_left_out"}
    assert data["drafts"] == {"email": None, "resume": None}


def test_people_payload_has_source_confidence_and_label(researched):
    people = researched["people"]
    assert 1 <= len(people) <= 3
    assert people[0]["label"] == "recruiter"
    for person in people:
        assert set(person) == PERSON_KEYS
        assert person["source_url"].startswith("https://")
        assert person["excerpt"]
        assert person["confidence"] in {"high", "medium", "low"}
        assert isinstance(person["company_confirmed"], bool)
        assert person["email_label"] == "unverified"


def test_unknown_listing_is_404(client):
    reply = client.get("/api/listings/999999")
    assert reply.status == 404
    assert set(reply.json) == {"error"}
    assert {"code", "message"} <= set(reply.json["error"])


def test_guess_can_be_marked_as_worked(client, researched):
    person = next(p for p in researched["people"] if p["email"])
    reply = client.post(f"/api/people/{person['id']}/guess", {"status": "confirmed"})
    assert reply.status == 200
    assert reply.json["person"]["guess_status"] == "confirmed"
    listing_id = researched["listing"]["id"]
    kept = client.get(f"/api/listings/{listing_id}").json["people"]
    assert [p["guess_status"] for p in kept if p["id"] == person["id"]] == ["confirmed"]


def test_wrong_guess_offers_the_second_option(client, researched):
    person = next(p for p in researched["people"] if p["email_alternate"])
    after = client.post(f"/api/people/{person['id']}/guess", {"status": "wrong"}).json["person"]
    assert after["email"] == person["email_alternate"]


@pytest.mark.parametrize("status", ["sent", "", None, 3])
def test_other_guess_statuses_are_refused(client, researched, status):
    person_id = researched["people"][0]["id"]
    assert client.post(f"/api/people/{person_id}/guess", {"status": status}).status == 422


def test_opt_out_removes_the_person(client, researched):
    person_id = researched["people"][0]["id"]
    listing_id = researched["listing"]["id"]
    assert client.post(f"/api/people/{person_id}/opt-out").json == {"removed": True}
    people = client.get(f"/api/listings/{listing_id}").json["people"]
    assert person_id not in [p["id"] for p in people]
    again = client.post(f"/api/listings/{listing_id}/research").json["people"]
    assert researched["people"][0]["name"] not in [p["name"] for p in again]


def test_pasted_job_is_added_and_repeats_are_recognised(client):
    job = {
        "company": "Larkspur Robotics",
        "title": "Junior developer",
        "url": "https://jobs.example.test/larkspur/1?utm_source=x",
        "locations": ["Guelph, ON"],
        "text": "We build small robots.",
    }
    first = client.post("/api/listings", job)
    assert first.status == 201
    assert first.json["duplicate"] is False
    listing = first.json["listing"]
    assert (listing["source"], listing["company"]) == ("pasted", "Larkspur Robotics")
    assert client.get(f"/api/listings/{listing['id']}").json["listing"]["description"]
    second = client.post("/api/listings", {**job, "url": "https://jobs.example.test/larkspur/1"})
    assert second.status == 200
    assert second.json["duplicate"] is True
    assert second.json["listing"]["id"] == listing["id"]


def test_pasted_job_names_the_missing_fields(client):
    reply = client.post("/api/listings", {"url": "javascript:alert(1)", "text": ""})
    assert reply.status == 422
    assert set(reply.json["error"]["fields"]) == {"company", "title", "url"}


def test_email_draft_round_trip(client, researched):
    listing_id = researched["listing"]["id"]
    person_id = researched["people"][1]["id"]
    path = f"/api/listings/{listing_id}/drafts/email"
    made = client.post(path, {"person_id": person_id})
    assert made.status == 201
    draft = made.json["draft"]
    assert set(draft) == {"content", "warnings"}
    assert set(draft["content"]) == {"subject", "body", "person_id"}
    assert draft["content"]["person_id"] == person_id
    edited = {**draft["content"], "body": "My own words\n\nwith two lines"}
    saved = client.put(path, edited)
    assert saved.status == 200
    assert set(saved.json) == {"warnings"}
    stored = client.get(f"/api/listings/{listing_id}").json["drafts"]["email"]
    assert stored["content"] == edited


def test_creating_a_draft_never_overwrites_edits_unless_asked(client, researched):
    path = f"/api/listings/{researched['listing']['id']}/drafts/email"
    person_id = researched["people"][0]["id"]
    client.post(path, {"person_id": person_id})
    client.put(path, {"subject": "Mine", "body": "Mine", "person_id": person_id})
    again = client.post(path, {"person_id": person_id})
    assert again.status == 409
    assert again.json["error"]["code"] == "draft_exists"
    replaced = client.post(path, {"person_id": person_id, "replace": True})
    assert replaced.status == 201
    assert replaced.json["draft"]["content"]["body"] != "Mine"


def test_email_draft_needs_a_person_from_this_listing(client, researched):
    path = f"/api/listings/{researched['listing']['id']}/drafts/email"
    assert client.post(path, {"person_id": 424242}).status == 404
    assert client.post(path, {}).status == 422


def test_resume_draft_round_trip_and_pdf(client, fresh):
    path = f"/api/listings/{fresh}/drafts/resume"
    made = client.post(path)
    assert made.status == 201
    assert set(made.json["draft"]["content"]) == RESUME_KEYS
    assert client.put(path, RESUME).status == 200
    stored = client.get(f"/api/listings/{fresh}").json["drafts"]["resume"]["content"]
    assert stored["experience"][0]["bullets"] == ["Built a tool"]
    pdf = client.get(f"/api/listings/{fresh}/resume.pdf")
    assert pdf.status == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.body.startswith(b"%PDF-")


def test_warnings_say_which_item_they_concern(client, fresh):
    path = f"/api/listings/{fresh}/drafts/resume"
    entry = RESUME["experience"][0]
    odd = {
        **RESUME,
        "experience": [
            {**entry, "bullets": ["Built a tool", "Wrote Fortran with Fortran"]},
            {**entry, "employer": "Nowhere Inc", "bullets": []},
        ],
        "skills": ["Python", "Cobol"],
    }
    warnings = client.put(path, odd).json["warnings"]
    for warning in warnings:
        assert set(warning) == {"section", "index", "bullet", "message"}
    places = {(w["section"], w["index"], w["bullet"]) for w in warnings}
    assert ("experience", 0, 1) in places
    assert ("experience", 0, 0) not in places
    assert ("experience", 1, None) in places
    assert ("skills", 1, None) in places


def test_unfinished_resume_entries_are_saved_as_typed(client, fresh):
    path = f"/api/listings/{fresh}/drafts/resume"
    unfinished = {
        **RESUME,
        "experience": [{"employer": "", "title": "", "dates": "", "location": "", "bullets": [""]}],
    }
    assert client.put(path, unfinished).status == 200
    stored = client.get(f"/api/listings/{fresh}").json["drafts"]["resume"]["content"]
    assert stored["experience"][0] == unfinished["experience"][0]


def test_email_warns_while_the_name_placeholder_is_there(client, researched):
    path = f"/api/listings/{researched['listing']['id']}/drafts/email"
    person_id = researched["people"][0]["id"]
    warned = client.put(
        path, {"subject": "Hi", "body": "Thanks,\n[Your name]", "person_id": person_id}
    ).json["warnings"]
    assert [w["section"] for w in warned] == ["body"]
    assert "[Your name]" in warned[0]["message"]
    signed = {"subject": "Hi", "body": "Thanks,\nRowan", "person_id": person_id}
    assert client.put(path, signed).json["warnings"] == []


@pytest.mark.parametrize(
    "bad",
    [
        [],
        {"education": []},
        {**RESUME, "skills": [1]},
        {**RESUME, "experience": ["x"]},
        {**RESUME, "experience": [{"employer": {"a": 1}}]},
        {**RESUME, "extra": 1},
    ],
)
def test_malformed_resume_is_refused(client, fresh, bad):
    assert client.put(f"/api/listings/{fresh}/drafts/resume", bad).status == 422


def test_a_resume_over_one_page_says_so(client, fresh):
    entry = {**RESUME["experience"][0], "bullets": ["Built a tool"] * 60}
    client.put(f"/api/listings/{fresh}/drafts/resume", {**RESUME, "experience": [entry]})
    pdf = client.get(f"/api/listings/{fresh}/resume.pdf")
    assert (pdf.status, pdf.json["error"]["code"]) == (422, "too_long")
    assert pdf.json["error"]["message"] == "The demo resume is longer than one page."


def test_pdf_without_a_draft_is_404(client, fresh):
    assert client.get(f"/api/listings/{fresh}/resume.pdf").status == 404


def test_refresh_payload(client):
    reply = client.post("/api/refresh")
    assert reply.status == 202
    assert set(reply.json["refresh"]) == {"running", "last_run_at", "added", "removed", "failed"}
    assert set(client.get("/api/refresh").json) == {"refresh"}


def test_the_apps_resume_holds_everything_from_the_profile(client, fresh):
    made = client.post(f"/api/listings/{fresh}/drafts/resume").json["draft"]
    assert made["warnings"] == []
    content = made["content"]
    profile = client.get("/api/profile").json
    school, project = content["education"][0], content["projects"][0]
    assert school["awards"] == profile["education"][0]["awards"] != []
    assert school["courses"] == profile["education"][0]["courses"] != []
    assert project["link"] == profile["projects"][0]["link"] != ""
    assert content["certificates"] == profile["skills"]["certificates"] != []
    assert content["spoken_languages"] == profile["skills"]["spoken"] != []


def test_edits_to_the_newer_fields_are_kept_and_checked(client, fresh):
    path = f"/api/listings/{fresh}/drafts/resume"
    content = client.post(path).json["draft"]["content"]
    content["education"][0]["awards"].append("Invented Medal")
    content["certificates"].append("Forklift licence")
    content["spoken_languages"].append("Klingon")
    content["projects"][0]["link"] = "https://elsewhere.example.test"
    warnings = client.put(path, content).json["warnings"]
    assert [(w["section"], w["index"]) for w in warnings] == [
        ("education", 0),
        ("projects", 0),
        ("certificates", 1),
        ("spoken_languages", 2),
    ]
    stored = client.get(f"/api/listings/{fresh}").json["drafts"]["resume"]["content"]
    assert stored == content
    pdf = client.get(f"/api/listings/{fresh}/resume.pdf").body
    for words in (b"Invented Medal", b"Forklift licence", b"Klingon", b"Rowan Ellery-Marsh"):
        assert words in pdf


def test_a_resume_saved_before_the_newer_fields_still_opens(start, fresh):
    stages = demo_stages(delay=0)
    old = {**RESUME, "projects": [{"name": "Tidepool", "dates": "2026"}]}
    stages.store.save_draft(None, 1, "resume", old)
    client = start(stages)
    draft = client.get("/api/listings/1").json["drafts"]["resume"]
    assert draft["content"] == old
    assert client.get("/api/listings/1/resume.pdf").status == 200
    assert client.put("/api/listings/1/drafts/resume", old).status == 200


def test_the_first_facts_form_is_gone(client):
    for reply in (client.get("/api/facts"), client.put("/api/facts", {})):
        assert (reply.status, reply.json["error"]["code"]) == (404, "not_found")
