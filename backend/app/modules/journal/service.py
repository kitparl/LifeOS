
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, get_or_404
from app.core.timezone import utc_now
from app.modules.journal.models import DeletedJournalEntry, JournalEntry
from app.modules.journal.repository import JournalRepository
from app.modules.journal.schemas import JournalCreate, JournalListItem, JournalResponse, JournalUpdate


class JournalService:
    def __init__(self, db: AsyncSession):
        self.repo = JournalRepository(db)
        self.db = db

    async def list_entries(
        self,
        user_id: str,
        entry_type: str | None = None,
        search: str | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> tuple[list[JournalListItem], int]:
        entries, total = await self.repo.list_entries(
            user_id, entry_type=entry_type, search=search, limit=limit, offset=offset
        )
        return [JournalListItem.model_validate(e) for e in entries], total

    async def get_entry(self, user_id: str, entry_id: str) -> JournalResponse:
        entry = get_or_404(await self.repo.get_by_id(user_id, entry_id), "Journal entry not found")
        return JournalResponse.model_validate(entry)

    async def create_entry(self, user_id: str, data: JournalCreate) -> JournalResponse:
        entry = await self.repo.create(user_id, data)
        return JournalResponse.model_validate(entry)

    async def update_entry(self, user_id: str, entry_id: str, data: JournalUpdate) -> JournalResponse:
        entry = get_or_404(await self.repo.get_by_id(user_id, entry_id), "Journal entry not found")
        updated = await self.repo.update(entry, data)
        return JournalResponse.model_validate(updated)

    async def delete_entry(self, user_id: str, entry_id: str) -> None:
        entry = get_or_404(await self.repo.get_by_id(user_id, entry_id), "Journal entry not found")
        snapshot = JournalResponse.model_validate(entry).model_dump(mode="json")
        self.db.add(DeletedJournalEntry(id=entry.id, user_id=user_id, snapshot=snapshot))
        await self.repo.delete(entry)

    async def list_deleted(self, user_id: str) -> list[JournalListItem]:
        rows = await self.db.scalars(select(DeletedJournalEntry).where(
            DeletedJournalEntry.user_id == user_id,
            DeletedJournalEntry.deleted_at >= utc_now() - timedelta(days=7),
        ).order_by(DeletedJournalEntry.deleted_at.desc()).limit(100))
        return [JournalListItem.model_validate(row.snapshot) for row in rows]

    async def restore_entry(self, user_id: str, entry_id: str) -> JournalResponse:
        archived = get_or_404(
            await self.db.scalar(select(DeletedJournalEntry).where(
                DeletedJournalEntry.id == entry_id, DeletedJournalEntry.user_id == user_id,
                DeletedJournalEntry.deleted_at >= utc_now() - timedelta(days=7),
            )),
            "Deleted entry not found",
        )
        snapshot = JournalResponse.model_validate(archived.snapshot).model_dump()
        entry = JournalEntry(**{key: snapshot[key] for key in snapshot if key in JournalEntry.__table__.c})
        entry.user_id = user_id
        try:
            async with self.db.begin_nested():
                self.db.add(entry)
                await self.db.delete(archived)
                await self.db.flush()
        except IntegrityError as exc:
            raise ConflictError("An entry of this type already exists for that date") from exc
        return JournalResponse.model_validate(entry)

    async def purge_deleted(self) -> None:
        await self.db.execute(delete(DeletedJournalEntry).where(
            DeletedJournalEntry.deleted_at < utc_now() - timedelta(days=7),
        ))
