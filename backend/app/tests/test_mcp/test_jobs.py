"""Job applications through MCP."""

from datetime import timedelta

import pytest
from app.core.config import get_settings
from app.core.timezone import utc_now
from app.modules.files.service import FileService
from app.modules.integrations.mcp.auth import Principal
from app.modules.jobs.models import JobUploadLink
from app.modules.jobs.schemas import JobUpdate
from app.modules.jobs.service import JobService
from sqlalchemy import update

JOB = dict(company="Acme", role="Backend Dev", source="LinkedIn", searched_by="dot")


async def test_bots_add_read_and_update_jobs(call, keys, bob, endpoint):
    operation = keys()
    body = dict(**JOB, job_url="https://acme.example/1", posted_date="2026-12-18", resume_text="# Me", bot_note="Fit", match_score=82)
    job = await call("create_job", **body, **operation)
    assert (await call("create_job", **body, **operation))["replayed"] is True

    listed = await call("list_jobs", query="backend", status="saved", source="linkedin", searched_by="Dot")
    assert listed["items"][0]["match_score"] == 82
    assert listed["total"] == 1 and not {"resume_text", "bot_note", "notes"} & listed["items"][0].keys()
    assert (await call("list_jobs", posted_to="2026-12-17"))["total"] == 0
    wrong = await call("list_jobs", posted_from="2026-12-18", posted_to="2026-12-01", error="invalid_request")
    assert wrong["reason"] == "end_before_start"

    target = {"job_id": job["id"]}
    await call("update_job", **target, status="applied", cover_letter_text="Dear team", job_url=None, **keys())
    detail = await call("get_job", **target)
    assert (detail["status"], detail["cover_letter_text"], detail["job_url"]) == ("applied", "Dear team", None)
    assert (detail["resume_text"], detail["bot_note"]) == ("# Me", "Fit")
    refused = await call("update_job", **target, company=None, **keys(), error="invalid_request")
    assert refused["reason"] == "field_cannot_be_cleared"
    assert "dot" in (await call("list_job_options"))["searched_by"]

    await call("get_job", who=bob, **target, error="not_found")
    await call("update_job", who=bob, **target, status="offer", **keys(), error="not_found")
    assert (await call("list_jobs", who=bob))["total"] == 0


async def test_list_jobs_returns_most_recently_added_first(call, keys):
    await call("create_job", **JOB, posted_date="2026-12-18", **keys())
    latest = await call("create_job", **{**JOB, "company": "Other"}, **keys())
    page = await call("list_jobs", source="LinkedIn", limit=1)
    assert page["total"] == 2
    assert page["items"][0]["id"] == latest["id"]


async def test_the_users_own_notes_are_read_only(call, keys, endpoint):
    job = await call("create_job", **JOB, **keys())
    async with endpoint.factory.begin() as db:
        await JobService(db).update_job("alice", job["id"], JobUpdate(notes="Ask about salary"))
    await call("update_job", job_id=job["id"], notes="x", **keys(), error="invalid_arguments")
    await call("create_job", **{**JOB, "role": "Other"}, notes="x", **keys(), error="invalid_arguments")
    assert (await call("get_job", job_id=job["id"]))["notes"] == "Ask about salary"


async def test_duplicates_in_any_status(call, keys):
    first = await call("create_job", **JOB, job_url="https://acme.example/1", status="rejected", **keys())
    same_name = {**JOB, "company": " ACME ", "role": "backend dev"}
    same_link = {**JOB, "company": "Agency", "job_url": "https://acme.example/1"}
    for body in (same_name, same_link):
        found = await call("create_job", **body, **keys(), error="possible_duplicate")
        assert found["candidate_ids"] == [first["id"]]
    await call("create_job", **same_name, distinct_from=[first["id"]], **keys())
    await call("create_job", **{**JOB, "role": "Data Engineer"}, **keys())
    assert (await call("list_jobs"))["total"] == 3


async def test_bad_input_and_missing_permission(call, keys, actor):
    await call("create_job", **JOB, match_score=101, **keys(), error="invalid_arguments")
    bad = await call("create_job", **JOB, job_url="ftp://x", **keys(), error="invalid_arguments")
    assert bad["fields"] == ["job_url"]
    await call("create_job", company="A", role="B", source="LinkedIn", **keys(), error="invalid_arguments")
    reader = Principal(actor.grant, frozenset({"jobs:read"}))
    await call("create_job", who=reader, **JOB, **keys(), error="forbidden")
    await call("update_job", who=reader, job_id="x", status="offer", **keys(), error="forbidden")
    stranger = Principal(actor.grant, frozenset({"tasks:read"}))
    for name, arguments in (("list_jobs", {}), ("get_job", {"job_id": "x"}), ("list_job_options", {})):
        await call(name, who=stranger, **arguments, error="forbidden")


async def test_long_documents_in_any_script_stay_readable(call, keys):
    long = "अ" * 8000
    job = await call("create_job", **JOB, resume_text=long, cover_letter_text=long, **keys())
    assert (await call("get_job", job_id=job["id"]))["resume_text"] == long
    await call("update_job", job_id=job["id"], requirement=long, bot_note=long, **keys())
    await call("get_job", job_id=job["id"], error="result_too_large_reduce_limit")
    short = await call("get_job", job_id=job["id"], max_text=1000)
    assert short["resume_text"].startswith("अ" * 1000)


PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@pytest.fixture
def upload(client, isolated_uploads):
    async def run(link, content=PDF, expected=200):
        reply = await client.put("/api/v1/jobs/upload", content=content, headers={"Authorization": link["authorization"]})
        assert reply.status_code == expected, reply.text
        return reply.json()

    return run


async def test_bot_sends_a_finished_pdf(call, keys, upload, bob):
    target = {"job_id": (await call("create_job", **JOB, **keys()))["id"]}
    operation = keys()
    link = await call("create_job_upload_link", **target, document="resume", **operation)
    assert link["upload_url"].endswith("/api/v1/jobs/upload") and link["authorization"] in link["command"]
    assert (await call("get_job", **target))["resume_file"] is None

    stored = await upload(link)
    # A lost answer can be retried. The link accepts nothing else.
    assert await upload(link) == stored
    await upload(link, PDF + b"changed %%EOF", 409)
    again = await call("create_job_upload_link", **target, document="resume", **operation)
    assert again["replayed"] and again["authorization"] == link["authorization"]

    detail = await call("get_job", **target)
    assert detail["resume_file"]["id"] == stored["file_id"] and detail["cover_letter_file"] is None
    assert stored["filename"] == "acme-backend-dev-resume.pdf" and stored["size_bytes"] == len(PDF)

    # The same file may serve as both documents, and a newer PDF replaces the shown one.
    letter = await call("create_job_upload_link", **target, document="cover_letter", **keys())
    assert (await upload(letter))["file_id"] == stored["file_id"]
    newer = await upload(await call("create_job_upload_link", **target, document="resume", **keys()), PDF + b"%%EOF")
    detail = await call("get_job", **target)
    assert detail["resume_file"]["id"] == newer["file_id"] and detail["cover_letter_file"]["id"] == stored["file_id"]
    await call("create_job_upload_link", who=bob, **target, document="resume", **keys(), error="not_found")


async def test_upload_link_refuses_bad_files_and_tokens(call, keys, upload, client, endpoint, actor, monkeypatch):
    target = {"job_id": (await call("create_job", **JOB, **keys()))["id"]}
    link = await call("create_job_upload_link", **target, document="resume", **keys())
    for content in (b"", b"MZ not a pdf %%EOF", b"%PDF-1.4 cut off", b"--boundary\r\n" + PDF):
        await upload(link, content, 400)
    monkeypatch.setattr(get_settings(), "max_upload_bytes", 20)
    await upload(link, PDF, 413)
    monkeypatch.undo()
    await upload({"authorization": "Bearer wrong"}, PDF, 401)
    assert (await client.put("/api/v1/jobs/upload", content=PDF)).status_code == 401
    assert (await call("get_job", **target))["resume_file"] is None

    reader = Principal(actor.grant, frozenset({"jobs:read"}))
    await call("create_job_upload_link", who=reader, **target, document="resume", **keys(), error="forbidden")

    operation = keys()
    old = await call("create_job_upload_link", **target, document="resume", **operation)
    async with endpoint.factory.begin() as db:
        await db.execute(update(JobUploadLink).values(expires_at=utc_now() - timedelta(seconds=1)))
    await upload(old, PDF, 401)


async def test_removed_files_and_jobs_leave_nothing_behind(call, keys, upload, endpoint):
    target = {"job_id": (await call("create_job", **JOB, **keys()))["id"]}
    link = await call("create_job_upload_link", **target, document="resume", **keys())
    stored = await upload(link)
    async with endpoint.factory.begin() as db:
        await FileService(db).delete_file("alice", stored["file_id"])
    assert (await call("get_job", **target))["resume_file"] is None
    async with endpoint.factory.begin() as db:
        await JobService(db).delete_job("alice", target["job_id"])
    await upload(link, PDF, 401)
