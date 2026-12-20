"""Short-lived links that let a bot send one file to a section, as the editor's upload button does."""

import hashlib

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, UnauthorizedError, get_or_404
from app.core.timezone import as_utc, utc_now
from app.modules.files.service import FileService
from app.modules.files.upload_links import UPLOAD_LINK_TTL, NewUploadLink, new_token, token_hash
from app.modules.knowledge_notes.models import KnowledgeSection, KnowledgeUploadLink
from app.modules.knowledge_notes.repository import KnowledgeNotesRepository
from app.modules.knowledge_notes.schemas import SectionUpdate, SectionUploadResult
from app.modules.knowledge_notes.service import file_content_url


def _markdown_link(filename: str, content_type: str, file_id: str) -> str:
    name = "".join(ch for ch in filename if ch not in "[]\r\n") or "file"
    bang = "!" if content_type.startswith("image/") else ""
    return f"{bang}[{name}]({file_content_url(file_id)})"


class KnowledgeUploadService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = KnowledgeNotesRepository(db)
        self.files = FileService(db)

    async def create_link(self, user_id: str, section_id: str, filename: str, inline: bool) -> NewUploadLink:
        section = get_or_404(await self.repo.get_section(user_id, section_id), "Section not found")
        now = utc_now()
        await self.db.execute(
            delete(KnowledgeUploadLink).where(
                KnowledgeUploadLink.user_id == user_id, KnowledgeUploadLink.expires_at < now
            )
        )
        token = new_token()
        link = KnowledgeUploadLink(
            user_id=user_id,
            section_id=section.id,
            filename=filename,
            inline=inline,
            token_hash=token_hash(token),
            expires_at=now + UPLOAD_LINK_TTL,
        )
        self.db.add(link)
        await self.db.flush()
        return NewUploadLink(token=token, expires_at=link.expires_at)

    async def check(self, token: str, *, lock: bool = False) -> KnowledgeUploadLink:
        query = select(KnowledgeUploadLink).where(KnowledgeUploadLink.token_hash == token_hash(token))
        link = await self.db.scalar(query.with_for_update().execution_options(populate_existing=True) if lock else query)
        if link is None or as_utc(link.expires_at) <= utc_now():
            raise UnauthorizedError("This upload link is invalid or has expired. Ask for a new one.")
        return link

    async def store(self, token: str, content: bytes) -> SectionUploadResult:
        """Save the file on the section. Sending the same file again returns the first result."""
        link = await self.check(token)
        # Locked, so the text cannot change before the link is added. The section comes first, as in a
        # section delete, which cascades to its upload links.
        section = get_or_404(
            await self.db.scalar(
                select(KnowledgeSection)
                .where(KnowledgeSection.id == link.section_id, KnowledgeSection.user_id == link.user_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            ),
            "Section not found",
        )
        link = await self.check(token, lock=True)
        module = "knowledge_notes" if link.inline else "knowledge_notes_extra"
        stored = await self.files.repo.find_duplicate(
            link.user_id, hashlib.sha256(content).hexdigest(), module, section.id
        )
        if link.file_id:
            if stored is None or stored.id != link.file_id:
                raise ConflictError("This upload link was already used. Ask for a new one.")
        else:
            if stored is None:
                stored = await self.files.upload(
                    link.user_id, link.filename, content, "application/octet-stream", module, section.id
                )
            if link.inline and file_content_url(stored.id) not in section.content:
                text = _markdown_link(stored.filename, stored.content_type, stored.id)
                joined = f"{section.content.rstrip()}\n\n{text}" if section.content.strip() else text
                # Not the service's update: it deletes unlinked files, including ones an open editor has not saved.
                await self.repo.update_section(section, SectionUpdate(content=joined))
            link.file_id = stored.id
            await self.db.flush()
        return SectionUploadResult(
            section_id=section.id,
            file_id=stored.id,
            filename=stored.filename,
            size_bytes=stored.size_bytes,
            inline=link.inline,
        )
