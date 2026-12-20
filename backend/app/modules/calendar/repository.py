from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.calendar.models import CalendarEvent
from app.modules.calendar.schemas import EventCreate, EventUpdate


class CalendarRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_events(
        self, user_id: str, start: datetime | None = None, end: datetime | None = None
    ) -> list[CalendarEvent]:
        q = select(CalendarEvent).where(CalendarEvent.user_id == user_id)
        if start is not None and end is not None:
            # Overlap query, plus recurring templates that began before the window
            # but still generate occurrences inside it.
            q = q.where(
                CalendarEvent.starts_at < end,
                (CalendarEvent.ends_at > start)
                | (
                    (CalendarEvent.starts_at >= start)
                    & (CalendarEvent.ends_at.is_(None) | (CalendarEvent.ends_at <= CalendarEvent.starts_at))
                )
                | (CalendarEvent.recurrence != "none"),
            )
        elif start is not None:
            q = q.where(CalendarEvent.starts_at >= start)
        elif end is not None:
            q = q.where(CalendarEvent.starts_at <= end)
        q = q.order_by(CalendarEvent.starts_at.asc())
        result = await self.db.execute(q)
        return list(result.scalars().all())

    async def list_categories(self, user_id: str) -> list[str]:
        result = await self.db.execute(
            select(CalendarEvent.category)
            .where(CalendarEvent.user_id == user_id)
            .distinct()
            .order_by(CalendarEvent.category)
        )
        return [c for c in result.scalars().all() if c]

    async def get_by_id(self, user_id: str, event_id: str, *, lock: bool = False) -> CalendarEvent | None:
        query = select(CalendarEvent).where(CalendarEvent.id == event_id, CalendarEvent.user_id == user_id)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def create(self, user_id: str, data: EventCreate) -> CalendarEvent:
        event = CalendarEvent(
            user_id=user_id,
            title=data.title,
            description=data.description,
            starts_at=data.starts_at,
            ends_at=data.ends_at,
            all_day=data.all_day,
            category=data.category,
            recurrence=data.recurrence,
            event_kind=data.event_kind,
            location=data.location,
        )
        self.db.add(event)
        await self.db.flush()
        await self.db.refresh(event)
        return event

    async def update(self, event: CalendarEvent, data: EventUpdate) -> CalendarEvent:
        payload = data.model_dump(exclude_unset=True)
        if payload.get("event_kind") == "birthday":
            payload["recurrence"] = "yearly"
        for key, value in payload.items():
            setattr(event, key, value)
        await self.db.flush()
        await self.db.refresh(event)
        return event

    async def delete(self, event: CalendarEvent) -> None:
        await self.db.delete(event)
        await self.db.flush()
