"""Job applications with a resume and cover letter for each job. The user's own notes are not written here.

PDFs never pass through MCP. A bot asks for a short-lived link and sends the file there.
"""

from typing import Annotated

from pydantic import Field

from app.core.pagination import Pagination
from app.modules.jobs.schemas import (
    JobCreate,
    JobDetail,
    JobDocument,
    JobFilter,
    JobListItem,
    JobOptions,
    JobStatus,
    JobUpdate,
    Score,
)
from app.modules.jobs.service import JobService
from app.modules.jobs.uploads import JobUploadService

from ..errors import require_distinct
from ..registry import Brief, Context, Input, NamedWrite, Page, Registry, Write
from .common import LongText, SearchText, changes
from .dates import CalendarDate, check_order
from .productivity import KEYS, Results, Saved
from .tasks import EntityId
from .uploads import UploadLink, UploadRequest, link_fields, public_origin

Title = Annotated[str, Field(min_length=1, max_length=200)]
Label = Annotated[str, Field(min_length=1, max_length=64)]
Link = Annotated[str, Field(max_length=2048, description="http or https address.")]
CLEARABLE = frozenset(
    {
        "requirement",
        "job_url",
        "posted_date",
        "match_score",
        "bot_note",
        "resume_text",
        "resume_url",
        "cover_letter_text",
        "cover_letter_url",
    }
)


class JobQuery(Page):
    query: SearchText | None = Field(None, description="Words in the company, role or requirement.")
    status: JobStatus | None = None
    source: Label | None = None
    searched_by: Label | None = None
    posted_from: CalendarDate | None = Field(None, description="First posting day.")
    posted_to: CalendarDate | None = Field(None, description="Last posting day, included.")


class JobId(Input):
    job_id: EntityId


class JobRead(JobId, Brief):
    """One job, optionally with shortened text."""


class NewJob(NamedWrite):
    company: Title
    role: Title
    searched_by: Label = Field(description="Your own bot name, such as dot, muse or duet.")
    source: Label = Field(description="Where the job was found, such as LinkedIn, Naukri or Company site.")
    job_url: Link | None = None
    requirement: LongText | None = None
    posted_date: CalendarDate | None = Field(None, description="Day the job was posted. Omit it if unknown.")
    status: JobStatus = "saved"
    match_score: Score | None = None
    bot_note: LongText | None = Field(None, description="Your note to the user about this job.")
    resume_text: LongText | None = Field(None, description="Resume for this job, as Markdown.")
    resume_url: Link | None = None
    cover_letter_text: LongText | None = Field(None, description="Cover letter for this job, as Markdown.")
    cover_letter_url: Link | None = None


class JobPatch(Write, JobId):
    company: Title | None = None
    role: Title | None = None
    searched_by: Label | None = None
    source: Label | None = None
    job_url: Link | None = None
    requirement: LongText | None = None
    posted_date: CalendarDate | None = None
    status: JobStatus | None = None
    match_score: Score | None = None
    bot_note: LongText | None = None
    resume_text: LongText | None = None
    resume_url: Link | None = None
    cover_letter_text: LongText | None = None
    cover_letter_url: Link | None = None


class JobUpload(UploadLink):
    document: JobDocument


class JobUploadRequest(UploadRequest, JobId):
    document: JobDocument


async def list_jobs(ctx: Context, args: JobQuery) -> Results[JobListItem]:
    """List or search the user's job applications, most recently added first. Read one by ID for its documents and notes."""
    check_order(args.posted_from, args.posted_to)
    filters = JobFilter(args.query, args.status, args.source, args.searched_by, args.posted_from, args.posted_to)
    items, total = await JobService(ctx.db).list_jobs(ctx.user_id, filters, Pagination(args.limit, args.offset))
    # The user's own note is not part of the list for bots.
    return Results[JobListItem](items=[JobListItem.model_validate(item, from_attributes=True) for item in items], total=total)


async def get_job(ctx: Context, args: JobRead) -> JobDetail:
    """Read one job with its requirement, notes, resume and cover letter. resume_file and cover_letter_file are PDFs already stored. If the result is too large, set max_text."""
    return await JobService(ctx.db).get_job(ctx.user_id, args.job_id)


async def list_job_options(ctx: Context, args: Input) -> JobOptions:
    """List source and searched_by names. Reuse one of these before inventing a new one."""
    return await JobService(ctx.db).options(ctx.user_id)


async def create_job(ctx: Context, args: NewJob) -> Saved:
    """Add one job the user should see. A job with the same link, or the same company and role, is a possible duplicate in any status."""
    service = JobService(ctx.db)
    data = JobCreate(**args.model_dump(exclude=KEYS))
    require_distinct(await service.duplicate_candidates(ctx.user_id, data), args.distinct_from)
    return Saved(id=(await service.create_job(ctx.user_id, data)).id)


async def update_job(ctx: Context, args: JobPatch) -> Saved:
    """Patch one job. Omit unchanged fields and use null to clear an optional one. New text replaces the whole field, so read the job first."""
    data = JobUpdate(**changes(args, "job_id", clearable=CLEARABLE))
    return Saved(id=(await JobService(ctx.db).update_job(ctx.user_id, args.job_id, data)).id)


async def create_job_upload_link(ctx: Context, args: JobUploadRequest) -> JobUpload:
    """Get a private 15 minute link to send one finished PDF for a job. Use it only if you can run commands that reach the address. Otherwise save resume_text or cover_letter_text, which LifeOS turns into a PDF. Report success only after the upload returns a file_id."""
    public_origin()
    link = await JobUploadService(ctx.db).create_link(ctx.user_id, args.job_id, args.document)
    fields = link_fields("/api/v1/jobs/upload", link, "FILE.pdf")
    return JobUpload(id=args.job_id, document=args.document, **fields)


def register(registry: Registry) -> None:
    for handler in (list_jobs, get_job, list_job_options):
        registry.register(handler, "jobs", "sensitive_read", "jobs:read")
    for handler in (create_job, update_job, create_job_upload_link):
        registry.register(handler, "jobs", "sensitive_write", "jobs:read", "jobs:write", replaces=handler is update_job)
