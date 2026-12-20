from datetime import date

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.exceptions import UnauthorizedError
from app.core.pagination import Pagination, pagination_params
from app.modules.auth.models import User
from app.modules.files.upload_links import receive_file, upload_token
from app.modules.jobs.export import job_markdown, job_slug
from app.modules.jobs.schemas import (
    JobCreate,
    JobDetail,
    JobDocument,
    JobFilter,
    JobListItem,
    JobOptions,
    JobResponse,
    JobStatus,
    JobUpdate,
    JobUploadResult,
)
from app.modules.jobs.service import JobService
from app.modules.jobs.uploads import JobUploadService

router = APIRouter(prefix="/jobs", tags=["jobs"])


def job_filter(
    search: str | None = Query(default=None, max_length=200),
    job_status: JobStatus | None = Query(default=None, alias="status"),
    source: str | None = Query(default=None, max_length=64),
    searched_by: str | None = Query(default=None, max_length=64),
    posted_from: date | None = Query(default=None),
    posted_to: date | None = Query(default=None),
) -> JobFilter:
    return JobFilter(search, job_status, source, searched_by, posted_from, posted_to)


def _attachment(content: str | bytes, media_type: str, filename: str) -> Response:
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    return Response(content=content, media_type=media_type, headers=headers)


@router.get("", response_model=list[JobListItem])
async def list_jobs(
    response: Response,
    filters: JobFilter = Depends(job_filter),
    page: Pagination = Depends(pagination_params),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items, total = await JobService(db).list_jobs(user.id, filters, page)
    response.headers["X-Total-Count"] = str(total)
    return items


@router.post("", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
async def create_job(
    data: JobCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await JobService(db).create_job(user.id, data)


# Fixed paths come before /{job_id}.
@router.get("/options", response_model=JobOptions)
async def job_options(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await JobService(db).options(user.id)


@router.get("/export")
async def export_jobs(
    filters: JobFilter = Depends(job_filter),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Every job that matches the filters, with all fields."""
    return _attachment(await JobService(db).export_csv(user.id, filters), "text/csv", "lifeos-jobs.csv")


@router.put("/upload", response_model=JobUploadResult)
async def upload_document(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(upload_token),
    db: AsyncSession = Depends(get_db),
):
    """Receives one PDF from a bot. The bearer token comes from an upload link, not from a LifeOS session."""
    if credentials is None:
        raise UnauthorizedError("Upload token required")
    service = JobUploadService(db)
    await service.check(credentials.credentials)
    # A slow upload must not hold a database connection.
    await db.commit()
    return await service.store(credentials.credentials, await receive_file(request))


@router.get("/{job_id}", response_model=JobDetail)
async def get_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await JobService(db).get_job(user.id, job_id)


@router.get("/{job_id}/export")
async def export_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job = await JobService(db).get_job(user.id, job_id)
    return _attachment(job_markdown(job), "text/markdown", f"{job_slug(job.company, job.role)}.md")


@router.get("/{job_id}/pdf/{document}")
async def document_pdf(
    job_id: str,
    document: JobDocument,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """The saved resume or cover letter text as a PDF."""
    job, content = await JobService(db).document_pdf(user.id, job_id, document)
    name = f"{job_slug(job.company, job.role)}-{document.replace('_', '-')}.pdf"
    return _attachment(content, "application/pdf", name)


@router.patch("/{job_id}", response_model=JobResponse)
async def update_job(
    job_id: str,
    data: JobUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await JobService(db).update_job(user.id, job_id, data)


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await JobService(db).delete_job(user.id, job_id)
