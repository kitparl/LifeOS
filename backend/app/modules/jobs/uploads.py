"""Short-lived links that let a bot send one finished PDF, because MCP itself carries no files.

The link allows one document of one job. Only a hash of its token is stored.
"""

import hashlib

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ConflictError, UnauthorizedError, get_or_404
from app.core.timezone import as_utc, utc_now
from app.modules.files.service import FileService
from app.modules.files.upload_links import UPLOAD_LINK_TTL, NewUploadLink, new_token, token_hash
from app.modules.jobs.export import job_slug
from app.modules.jobs.models import JobUploadLink
from app.modules.jobs.repository import JobRepository
from app.modules.jobs.schemas import FILE_MODULE, JobDocument, JobUploadResult

PDF_MIME = "application/pdf"


def _check_pdf(content: bytes) -> None:
    if not content.startswith(b"%PDF-"):
        raise BadRequestError("The file is not a PDF. Send the raw PDF bytes as the request body.")
    if b"%%EOF" not in content[-2048:]:
        raise BadRequestError("The PDF is incomplete.")


class JobUploadService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.jobs = JobRepository(db)
        self.files = FileService(db)

    async def create_link(self, user_id: str, job_id: str, document: JobDocument) -> NewUploadLink:
        job = get_or_404(await self.jobs.get_by_id(user_id, job_id), "Job not found")
        now = utc_now()
        await self.db.execute(
            delete(JobUploadLink).where(JobUploadLink.user_id == user_id, JobUploadLink.expires_at < now)
        )
        token = new_token()
        link = JobUploadLink(
            user_id=user_id,
            job_id=job.id,
            document=document,
            token_hash=token_hash(token),
            expires_at=now + UPLOAD_LINK_TTL,
        )
        self.db.add(link)
        await self.db.flush()
        return NewUploadLink(token=token, expires_at=link.expires_at)

    async def check(self, token: str, *, lock: bool = False) -> JobUploadLink:
        query = select(JobUploadLink).where(JobUploadLink.token_hash == token_hash(token))
        link = await self.db.scalar(query.with_for_update() if lock else query)
        if link is None or as_utc(link.expires_at) <= utc_now():
            raise UnauthorizedError("This upload link is invalid or has expired. Ask for a new one.")
        return link

    async def store(self, token: str, content: bytes) -> JobUploadResult:
        """Save the PDF and attach it to the job. Sending the same file again returns the first result."""
        _check_pdf(content)
        link = await self.check(token, lock=True)
        job = get_or_404(await self.jobs.get_by_id(link.user_id, link.job_id), "Job not found")
        stored = await self.files.repo.find_duplicate(
            link.user_id, hashlib.sha256(content).hexdigest(), FILE_MODULE, job.id
        )
        if link.file_id and (stored is None or stored.id != link.file_id):
            raise ConflictError("This upload link was already used. Ask for a new one.")
        if stored is None:
            filename = f"{job_slug(job.company, job.role)}-{link.document.replace('_', '-')}.pdf"
            stored = await self.files.upload(link.user_id, filename, content, PDF_MIME, FILE_MODULE, job.id)
        link.file_id = stored.id
        setattr(job, f"{link.document}_file_id", stored.id)
        await self.db.flush()
        return JobUploadResult(
            job_id=job.id,
            document=link.document,
            file_id=stored.id,
            filename=stored.filename,
            size_bytes=stored.size_bytes,
        )
