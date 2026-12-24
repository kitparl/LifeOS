import csv
import io

import pytest
from app.modules.jobs.pdf import document_pdf

API = "/api/v1/jobs"


async def sign_up(client, name):
    body = {"username": name, "email": f"{name}@example.com", "password": "password123", "display_name": name}
    reply = await client.post("/api/v1/auth/register", json=body)
    return {"Authorization": f"Bearer {reply.json()['access_token']}"}


@pytest.fixture
async def headers(client):
    return await sign_up(client, "jobs_owner")


@pytest.fixture
def add(client, headers):
    async def run(company="Acme", role="Backend Dev", **fields):
        reply = await client.post(API, headers=headers, json={"company": company, "role": role, **fields})
        assert reply.status_code == 201, reply.text
        return reply.json()

    return run


@pytest.fixture
def companies(client, headers):
    async def run(**params):
        reply = await client.get(API, headers=headers, params=params)
        assert reply.status_code == 200, reply.text
        return [row["company"] for row in reply.json()], int(reply.headers["X-Total-Count"])

    return run


async def test_job_lifecycle_and_ownership(client, headers, add):
    job = await add(company="  Acme ", job_url="https://acme.example/1", resume_text="# Me", notes=" ")
    assert (job["company"], job["status"], job["source"], job["searched_by"]) == ("Acme", "saved", "Other", "manual")
    assert job["notes"] is None
    url = f"{API}/{job['id']}"

    changed = (await client.patch(url, headers=headers, json={"status": "applied", "job_url": None})).json()
    assert changed["status"] == "applied" and changed["job_url"] is None and changed["resume_text"] == "# Me"

    other = await sign_up(client, "jobs_other")
    for reply in (
        await client.get(url, headers=other),
        await client.get(f"{url}/export", headers=other),
        await client.patch(url, headers=other, json={"status": "offer"}),
        await client.delete(url, headers=other),
    ):
        assert reply.status_code == 404
    assert (await client.get(API, headers=other)).json() == []
    assert (await client.get(API)).status_code == 401

    assert (await client.delete(url, headers=headers)).status_code == 204
    assert (await client.get(url, headers=headers)).status_code == 404


@pytest.mark.parametrize(
    "fields",
    [
        {"company": " "},
        {"role": None},
        {"status": "hired"},
        {"status": None},
        {"source": None},
        {"job_url": "javascript:alert(1)"},
        {"resume_url": "drive.google.com/x"},
        {"resume_text": "x" * 8001},
        {"match_score": 101},
        {"match_score": -1},
        {"match_score": 82.5},
    ],
)
async def test_invalid_values_are_refused(client, headers, add, fields):
    job = await add()
    body = {"company": "A", "role": "B", **fields}
    assert (await client.post(API, headers=headers, json=body)).status_code == 422
    assert (await client.patch(f"{API}/{job['id']}", headers=headers, json=fields)).status_code == 422


async def test_filters_order_and_pages(client, headers, add, companies):
    first = await add("New", posted_date="2026-12-18", source="LinkedIn", searched_by="Dot", role="Data Engineer")
    await add("Old", posted_date="2026-12-01", source="Naukri", searched_by="dot", status="rejected")
    await add("Undated", source="linkedin", requirement="Kotlin 100%")
    changed = await client.patch(f"{API}/{first['id']}", headers=headers, json={"notes": "Follow up"})
    assert changed.status_code == 200

    assert await companies() == (["Undated", "Old", "New"], 3)
    assert await companies(limit=1, offset=2) == (["New"], 3)
    assert await companies(source="LinkedIn") == (["Undated", "New"], 2)
    assert await companies(searched_by="dot") == (["Old", "New"], 2)
    assert await companies(status="rejected") == (["Old"], 1)
    assert await companies(search="data eng") == (["New"], 1)
    assert await companies(search="0%") == (["Undated"], 1)
    assert await companies(posted_from="2026-12-01", posted_to="2026-12-01") == (["Old"], 1)
    assert await companies(posted_from="2026-12-02") == (["New"], 1)

    reply = await client.get(f"{API}/export", headers=headers, params={"source": "LinkedIn"})
    rows = csv.DictReader(io.StringIO(reply.content.decode("utf-8-sig"), newline=""))
    assert [row["company"] for row in rows] == ["Undated", "New"]


async def test_list_leaves_out_long_text(client, headers, add):
    await add(requirement="x" * 1000, resume_text="secret", bot_note="note")
    row = (await client.get(API, headers=headers)).json()[0]
    assert row["requirement_preview"] == "x" * 300 + "…"
    assert not {"requirement", "resume_text", "cover_letter_text", "bot_note"} & row.keys()


async def test_list_shows_the_users_own_note_and_the_not_interested_status(client, headers, add):
    await add("Closed", status="not_available")
    job = await add(notes="Salary too low", status="not_interested")
    rows = {r["company"]: r for r in (await client.get(API, headers=headers)).json()}
    assert rows["Closed"]["status"] == "not_available"
    row = next(r for r in rows.values() if r["status"] == "not_interested")
    assert row["notes"] == "Salary too low"
    changed = await client.patch(f"{API}/{job['id']}", headers=headers, json={"notes": "Call back"})
    assert changed.json()["notes"] == "Call back"
    assert (await client.get(API, headers=headers, params={"status": "not_interested"})).json()[0]["notes"] == "Call back"


async def test_match_score_is_optional_and_keeps_zero(client, headers, add):
    unscored, zero = await add("Unscored"), await add("Zero", match_score=0)
    assert unscored["match_score"] is None
    rows = {row["company"]: row["match_score"] for row in (await client.get(API, headers=headers)).json()}
    assert rows == {"Unscored": None, "Zero": 0}
    assert "**Match:** 0/100" in (await client.get(f"{API}/{zero['id']}/export", headers=headers)).text
    assert "Match" not in (await client.get(f"{API}/{unscored['id']}/export", headers=headers)).text


async def test_options_add_names_already_used(client, headers, add):
    await add(source="Wellfound", searched_by="DOT")
    options = (await client.get(f"{API}/options", headers=headers)).json()
    assert "Wellfound" in options["sources"] and "LinkedIn" in options["sources"]
    assert options["searched_by"] == ["dot", "duet", "manual", "muse"]


async def test_csv_follows_filters_and_is_safe(client, headers, add):
    await add("=HYPERLINK(1)", status="applied", resume_text="Résumé\nline 2", cover_letter_text="Dear")
    await add("Hidden")
    reply = await client.get(f"{API}/export", headers=headers, params={"status": "applied"})
    assert reply.headers["content-type"].startswith("text/csv")
    assert reply.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(io.StringIO(reply.content.decode("utf-8-sig"), newline="")))
    assert len(rows) == 1
    assert rows[0]["company"] == "'=HYPERLINK(1)"
    assert rows[0]["resume_text"] == "Résumé\nline 2" and rows[0]["cover_letter_text"] == "Dear"

    none = await client.get(f"{API}/export", headers=headers, params={"status": "offer"})
    assert none.text.lstrip("\ufeff").startswith("company,role,") and len(none.text.splitlines()) == 1


async def test_one_job_as_markdown(client, headers, add):
    job = await add("Müller & Co", bot_note="Strong match", cover_letter_text="Dear team", posted_date="2026-12-18")
    reply = await client.get(f"{API}/{job['id']}/export", headers=headers)
    assert 'filename="m-ller-co-backend-dev.md"' in reply.headers["content-disposition"]
    for part in ("# Backend Dev at Müller & Co", "- **Posted:** 2026-12-18", "## Bot note\n\nStrong match", "Dear team"):
        assert part in reply.text
    assert "## Resume" not in reply.text


async def test_files_go_with_the_job_and_export_page_includes_jobs(client, headers, add):
    job = await add(resume_text="# Me")
    files = {"file": ("resume.txt", b"my resume", "text/plain")}
    data = {"module": "jobs", "entity_id": job["id"]}
    assert (await client.post("/api/v1/files/upload", headers=headers, files=files, data=data)).status_code == 201

    exported = (await client.get("/api/v1/export/jobs", headers=headers)).json()
    assert exported[0]["company"] == "Acme" and exported[0]["resume_text"] == "# Me" and "user_id" not in exported[0]

    await client.delete(f"{API}/{job['id']}", headers=headers)
    listed = await client.get("/api/v1/files", headers=headers, params={"module": "jobs"})
    assert listed.json() == []
    empty = await client.get("/api/v1/export/jobs", headers=headers, params={"format": "csv"})
    assert empty.text.strip() == "empty"


RESUME = """# Asha Müller
asha@example.com | [GitHub](https://github.com/a_b_c?x=1&y=2)

## Experience
- **Lead** engineer at *Acme* & Co <2020–2024> ✅
  - Saved ₹5 lakh
1. First

---
**broken *marks** here*
"""


async def test_saved_text_becomes_a_pdf(client, headers, add):
    job = await add(resume_text=RESUME)
    url = f"{API}/{job['id']}/pdf"
    reply = await client.get(f"{url}/resume", headers=headers)
    assert reply.status_code == 200 and reply.headers["content-type"] == "application/pdf"
    assert reply.content.startswith(b"%PDF-")
    assert 'filename="acme-backend-dev-resume.pdf"' in reply.headers["content-disposition"]
    assert (await client.get(f"{url}/cover_letter", headers=headers)).status_code == 404
    assert (await client.get(f"{url}/notes", headers=headers)).status_code == 422
    assert (await client.get(f"{url}/resume", headers=await sign_up(client, "jobs_pdf_other"))).status_code == 404


@pytest.mark.parametrize(
    "line, address",
    [
        ("### [LifeOS](https://github.com/me/life_os_app?a=1&b=2) | Python", "https://github.com/me/life_os_app?a=1&b=2"),
        ("- **[LifeOS](https://life.example/_x_)** - planner", "https://life.example/_x_"),
        ("- [**LifeOS**](https://life.example) - planner", "https://life.example"),
        ("[Wiki](https://x.example/a_(b))", "https://x.example/a_\\(b\\)"),
        ("[Site](life.example)", "https://life.example"),
        ("Code: https://github.com/me/app.", "https://github.com/me/app"),
        ("linkedin.com/in/me | github.com/me", "https://linkedin.com/in/me"),
        ("linkedin.com/in/me | github.com/me", "https://github.com/me"),
        ("**asha.m@example.com**", "mailto:asha.m@example.com"),
        ("| [A](https://a.example) | B |", "https://a.example"),
    ],
)
def test_project_links_stay_clickable(line, address):
    assert f"/URI ({address})".encode() in document_pdf("Resume", line)


@pytest.mark.parametrize("line", ["Node.js, Python 3.10/3.11 and CI/CD", "[x](javascript:alert(1))", "**a *b** c*"])
def test_other_text_makes_no_links(line):
    content = document_pdf("Resume", line)
    assert content.startswith(b"%PDF-") and b"(javascript" not in content
    assert line.startswith("[") or b"/URI" not in content


async def test_pdf_never_silently_drops_letters(client, headers, add):
    job = await add(resume_text="# आशा")
    reply = await client.get(f"{API}/{job['id']}/pdf/resume", headers=headers)
    assert reply.status_code == 400 and "letters" in reply.json()["detail"]
