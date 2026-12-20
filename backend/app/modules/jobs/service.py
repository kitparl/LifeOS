import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import get_or_404
from app.core.pagination import Pagination
from app.core.taxonomy import merge_names
from app.modules.files.repository import FileRepository
from app.modules.jobs.export import jobs_csv
from app.modules.jobs.models import SUGGESTED_SEARCHED_BY, SUGGESTED_SOURCES, JobApplication
from app.modules.jobs.pdf import document_pdf
from app.modules.jobs.repository import JobRepository
from app.modules.jobs.schemas import (
    FILE_MODULE,
    JobCreate,
    JobDetail,
    JobDocument,
    JobFile,
    JobFilter,
    JobListItem,
    JobOptions,
    JobResponse,
    JobUpdate,
)


class JobService:
    def __init__(self, db: AsyncSession):
        self.repo = JobRepository(db)
        self.files = FileRepository(db)

    async def list_jobs(self, user_id: str, filters: JobFilter, page: Pagination) -> tuple[list[JobListItem], int]:
        jobs, total = await self.repo.list_page(user_id, filters, page)
        return [JobListItem.model_validate(job) for job in jobs], total

    async def options(self, user_id: str) -> JobOptions:
        """Suggested names plus the ones already used in this user's jobs."""
        return JobOptions(
            sources=merge_names(SUGGESTED_SOURCES, await self.repo.used_values(user_id, JobApplication.source)),
            searched_by=merge_names(
                SUGGESTED_SEARCHED_BY, await self.repo.used_values(user_id, JobApplication.searched_by)
            ),
        )

    async def duplicate_candidates(self, user_id: str, data: JobCreate) -> list[str]:
        return await self.repo.duplicate_candidates(user_id, data.company, data.role, data.job_url)

    async def get_job(self, user_id: str, job_id: str) -> JobDetail:
        job = await self._owned(user_id, job_id)
        files = {
            file.id: JobFile.model_validate(file)
            for file in await self.files.list_for_entities(user_id, [job.id], modules=[FILE_MODULE])
        }
        return JobDetail(
            **JobResponse.model_validate(job).model_dump(),
            resume_file=files.get(job.resume_file_id or ""),
            cover_letter_file=files.get(job.cover_letter_file_id or ""),
        )

    async def create_job(self, user_id: str, data: JobCreate) -> JobResponse:
        return JobResponse.model_validate(await self.repo.create(user_id, data))

    async def update_job(self, user_id: str, job_id: str, data: JobUpdate) -> JobResponse:
        job = await self._owned(user_id, job_id)
        return JobResponse.model_validate(await self.repo.update(job, data))

    async def delete_job(self, user_id: str, job_id: str) -> None:
        job = await self._owned(user_id, job_id)
        await self.files.soft_delete_for_entities(user_id, FILE_MODULE, [job.id])
        await self.repo.delete(job)

    async def export_csv(self, user_id: str, filters: JobFilter) -> str:
        return jobs_csv(await self.repo.list_all(user_id, filters))

    async def document_pdf(self, user_id: str, job_id: str, document: JobDocument) -> tuple[JobApplication, bytes]:
        """The saved resume or cover letter text as a PDF."""
        job = await self._owned(user_id, job_id)
        text = get_or_404(getattr(job, f"{document}_text"), "This job has no text for that document")
        title = f"{document.replace('_', ' ').capitalize()} - {job.role} at {job.company}"
        return job, await asyncio.to_thread(document_pdf, title, text)

    async def _owned(self, user_id: str, job_id: str) -> JobApplication:
        return get_or_404(await self.repo.get_by_id(user_id, job_id), "Job not found")
