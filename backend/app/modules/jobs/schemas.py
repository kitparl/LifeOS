from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.core.text import is_http_url
from app.core.timezone import as_utc

JobDocument = Literal["resume", "cover_letter"]
JobStatus = Literal["saved", "applied", "interview", "offer", "rejected", "on_hold", "not_interested", "not_available"]

# The MCP read limit. Anything longer would reach a bot shortened.
JOB_TEXT_MAX = 8000
JOB_LINK_MAX = 2048
FILE_MODULE = "jobs"


def _blank_to_none(value: str | None) -> str | None:
    return value or None


def _check_link(value: str | None) -> str | None:
    if value and not is_http_url(value):
        raise ValueError("Link must start with http:// or https://")
    return value or None


# SQLite returns naive values; without an offset the browser would read them as local time.
UtcDatetime = Annotated[datetime, AfterValidator(as_utc)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Score = Annotated[int, Field(ge=0, le=100, description="How well the user matches the job, from 0 to 100.")]
OptionalText = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=JOB_TEXT_MAX)] | None,
    AfterValidator(_blank_to_none),
]
OptionalLink = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=JOB_LINK_MAX)] | None,
    AfterValidator(_check_link),
]


class JobCreate(BaseModel):
    company: Name
    role: Name
    requirement: OptionalText = None
    job_url: OptionalLink = None
    source: Label = "Other"
    searched_by: Label = "manual"
    posted_date: date | None = None
    status: JobStatus = "saved"
    match_score: Score | None = None
    bot_note: OptionalText = None
    notes: OptionalText = None
    resume_text: OptionalText = None
    resume_url: OptionalLink = None
    cover_letter_text: OptionalText = None
    cover_letter_url: OptionalLink = None


class JobUpdate(BaseModel):
    """Omitted fields stay unchanged. Null clears the optional ones."""

    company: Name | None = None
    role: Name | None = None
    requirement: OptionalText = None
    job_url: OptionalLink = None
    source: Label | None = None
    searched_by: Label | None = None
    posted_date: date | None = None
    status: JobStatus | None = None
    match_score: Score | None = None
    bot_note: OptionalText = None
    notes: OptionalText = None
    resume_text: OptionalText = None
    resume_url: OptionalLink = None
    cover_letter_text: OptionalText = None
    cover_letter_url: OptionalLink = None

    @field_validator("company", "role", "source", "searched_by", "status")
    @classmethod
    def required_when_sent(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("Cannot be empty")
        return value


class JobListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    company: str
    role: str
    requirement_preview: str | None = Field(description="Start of the requirement. Read the job for all of it.")
    job_url: str | None
    source: str
    searched_by: str
    posted_date: date | None
    status: JobStatus
    match_score: int | None
    created_at: UtcDatetime
    updated_at: datetime


class JobRow(JobListItem):
    """A row of the jobs table in the app, with the user's own note. Bots list jobs without it."""

    notes: str | None


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    company: str
    role: str
    requirement: str | None
    job_url: str | None
    source: str
    searched_by: str
    posted_date: date | None
    status: JobStatus
    match_score: int | None
    bot_note: str | None
    notes: str | None
    resume_text: str | None
    resume_url: str | None
    cover_letter_text: str | None
    cover_letter_url: str | None
    created_at: UtcDatetime
    updated_at: datetime


class JobFile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    size_bytes: int
    created_at: datetime


class JobDetail(JobResponse):
    """One job with the finished PDFs that a bot sent for it."""

    resume_file: JobFile | None = None
    cover_letter_file: JobFile | None = None


class JobUploadResult(BaseModel):
    job_id: str
    document: JobDocument
    file_id: str
    filename: str
    size_bytes: int


class JobOptions(BaseModel):
    sources: list[str]
    searched_by: list[str]


@dataclass(frozen=True)
class JobFilter:
    search: str | None = None
    status: JobStatus | None = None
    source: str | None = None
    searched_by: str | None = None
    posted_from: date | None = None
    posted_to: date | None = None
