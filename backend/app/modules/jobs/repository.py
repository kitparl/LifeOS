from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute, load_only
from sqlalchemy.sql import Select

from app.core.pagination import Pagination, paginate
from app.core.record_filter import contains
from app.modules.jobs.models import JobApplication, JobUploadLink
from app.modules.jobs.schemas import JobCreate, JobFilter, JobUpdate

# Resumes, letters and the bot's note are never loaded for a list. The user's own note is a table column.
_LIST_COLUMNS = load_only(
    JobApplication.company,
    JobApplication.role,
    JobApplication.requirement,
    JobApplication.job_url,
    JobApplication.source,
    JobApplication.searched_by,
    JobApplication.posted_date,
    JobApplication.status,
    JobApplication.match_score,
    JobApplication.notes,
    JobApplication.created_at,
    JobApplication.updated_at,
)


def _same(column: InstrumentedAttribute[str], value: str):
    return func.lower(func.trim(column)) == value.strip().lower()


class JobRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    def _filtered(self, user_id: str, filters: JobFilter) -> Select:
        q = select(JobApplication).where(JobApplication.user_id == user_id)
        if filters.search:
            q = q.where(
                contains(filters.search, JobApplication.company, JobApplication.role, JobApplication.requirement)
            )
        if filters.status:
            q = q.where(JobApplication.status == filters.status)
        if filters.source:
            q = q.where(_same(JobApplication.source, filters.source))
        if filters.searched_by:
            q = q.where(_same(JobApplication.searched_by, filters.searched_by))
        if filters.posted_from:
            q = q.where(JobApplication.posted_date >= filters.posted_from)
        if filters.posted_to:
            q = q.where(JobApplication.posted_date <= filters.posted_to)
        return q.order_by(
            JobApplication.posted_date.desc().nulls_last(), JobApplication.created_at.desc(), JobApplication.id
        )

    async def list_page(self, user_id: str, filters: JobFilter, page: Pagination) -> tuple[list[JobApplication], int]:
        return await paginate(self.db, self._filtered(user_id, filters).options(_LIST_COLUMNS), page)

    async def list_all(self, user_id: str, filters: JobFilter) -> list[JobApplication]:
        return list(await self.db.scalars(self._filtered(user_id, filters)))

    async def used_values(self, user_id: str, column: InstrumentedAttribute[str]) -> list[str]:
        return list(await self.db.scalars(select(column).where(JobApplication.user_id == user_id).distinct()))

    async def duplicate_candidates(self, user_id: str, company: str, role: str, job_url: str | None) -> list[str]:
        """Same link, or same company and role, in any status. Latest change first."""
        match = _same(JobApplication.company, company) & _same(JobApplication.role, role)
        if job_url:
            match = or_(match, JobApplication.job_url == job_url)
        q = select(JobApplication.id).where(JobApplication.user_id == user_id, match)
        return list(await self.db.scalars(q.order_by(JobApplication.updated_at.desc()).limit(5)))

    async def get_by_id(self, user_id: str, job_id: str) -> JobApplication | None:
        return await self.db.scalar(
            select(JobApplication).where(JobApplication.id == job_id, JobApplication.user_id == user_id)
        )

    async def create(self, user_id: str, data: JobCreate) -> JobApplication:
        job = JobApplication(user_id=user_id, **data.model_dump())
        self.db.add(job)
        await self.db.flush()
        await self.db.refresh(job)
        return job

    async def update(self, job: JobApplication, data: JobUpdate) -> JobApplication:
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(job, key, value)
        await self.db.flush()
        await self.db.refresh(job)
        return job

    async def delete(self, job: JobApplication) -> None:
        await self.db.execute(delete(JobUploadLink).where(JobUploadLink.job_id == job.id))
        await self.db.delete(job)
        await self.db.flush()
