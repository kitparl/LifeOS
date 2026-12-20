"""Jobs as a spreadsheet file, and one job as a Markdown document."""

import re

from app.core.csv_export import to_csv
from app.modules.jobs.models import JobApplication
from app.modules.jobs.schemas import JobResponse

_CSV_FIELDS = [name for name in JobResponse.model_fields if name != "id"]
# Excel reads a CSV as UTF-8 only when it starts with this mark.
_UTF8_BOM = "\ufeff"


def jobs_csv(jobs: list[JobApplication]) -> str:
    rows = (JobResponse.model_validate(job).model_dump(include=set(_CSV_FIELDS)) for job in jobs)
    return _UTF8_BOM + to_csv(_CSV_FIELDS, rows)


def job_markdown(job: JobResponse) -> str:
    facts = [
        ("Status", job.status.replace("_", " ").capitalize()),
        ("Match", None if job.match_score is None else f"{job.match_score}/100"),
        ("Source", job.source),
        ("Searched by", job.searched_by),
        ("Posted", job.posted_date),
        ("Job link", job.job_url),
        ("Resume link", job.resume_url),
        ("Cover letter link", job.cover_letter_url),
    ]
    sections = [
        ("Requirement", job.requirement),
        ("Bot note", job.bot_note),
        ("My notes", job.notes),
        ("Resume", job.resume_text),
        ("Cover letter", job.cover_letter_text),
    ]
    parts = [f"# {job.role} at {job.company}", "\n".join(f"- **{name}:** {value}" for name, value in facts if value)]
    parts += [f"## {name}\n\n{text}" for name, text in sections if text]
    return "\n\n".join(parts) + "\n"


def job_slug(company: str, role: str) -> str:
    """Start of a file name. ASCII only, because it goes into a response header."""
    return re.sub(r"[^a-z0-9]+", "-", f"{company} {role}".lower()).strip("-")[:80] or "job"
