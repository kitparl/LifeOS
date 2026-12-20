import calendar
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import CALENDAR_EVENT_CREATED, EntityCreated, event_bus
from app.core.exceptions import BadRequestError, get_or_404
from app.core.timezone import as_utc
from app.modules.calendar.models import CalendarEvent
from app.modules.calendar.repository import CalendarRepository
from app.modules.calendar.schemas import DEFAULT_CATEGORIES, EventCreate, EventListItem, EventResponse, EventUpdate

# Modules whose calendar events mirror an owning entity. Editing/deleting such an
# event from the Calendar propagates back to the source (two-way sync).
_RUNNING_SOURCE = "running"
# Imported from Google Calendar; edits/deletes are gated (read-only unless two-way).
_GOOGLE_SOURCE = "google_calendar"


def expand_recurring_event(
    event: CalendarEvent, start: datetime, end: datetime
) -> list[EventListItem]:
    """Expand a single recurring template into occurrences overlapping [start, end).

    Yearly Feb 29 anchors land on Feb 28 in non-leap years.
    """
    if not event.recurrence or event.recurrence == "none":
        return [EventListItem.model_validate(event)]

    duration = None
    if event.ends_at is not None and event.ends_at > event.starts_at:
        duration = event.ends_at - event.starts_at

    items: list[EventListItem] = []
    anchor = as_utc(event.starts_at)
    start = as_utc(start)
    end = as_utc(end)
    window_tz = anchor.tzinfo
    cursor_date = max(anchor.date(), (start.astimezone(window_tz) - (duration or timedelta())).date())
    last_date = end.astimezone(window_tz).date()
    event_kind = getattr(event, "event_kind", None) or "normal"

    while cursor_date <= last_date:
        include = False
        if event.recurrence == "daily":
            include = True
        elif event.recurrence == "weekly":
            include = cursor_date.weekday() == anchor.weekday()
        elif event.recurrence == "monthly":
            include = cursor_date.day == anchor.day
        elif event.recurrence == "yearly":
            # Same month/day; Feb 29 → Feb 28 in non-leap years
            if (anchor.month, anchor.day) == (2, 29) and not calendar.isleap(cursor_date.year):
                include = (cursor_date.month, cursor_date.day) == (2, 28)
            else:
                include = (cursor_date.month, cursor_date.day) == (anchor.month, anchor.day)

        if include and cursor_date >= anchor.date():
            starts_at = datetime.combine(cursor_date, anchor.timetz())
            ends_at = starts_at + duration if duration is not None else None
            before_window = ends_at <= start if duration and ends_at else starts_at < start
            if starts_at >= end or before_window:
                cursor_date += timedelta(days=1)
                continue
            items.append(
                EventListItem(
                    id=f"{event.id}:{cursor_date.isoformat()}",
                    title=event.title,
                    starts_at=starts_at,
                    ends_at=ends_at,
                    all_day=event.all_day,
                    category=event.category,
                    recurrence=event.recurrence,
                    event_kind=event_kind,
                    location=event.location,
                    source_module=event.source_module,
                    source_id=event.source_id or event.id,
                    is_free=bool(event.is_free),
                )
            )
        cursor_date += timedelta(days=1)

    return items


class CalendarService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = CalendarRepository(db)

    async def list_events(
        self,
        user_id: str,
        start=None,
        end=None,
        limit: int | None = 25,
        offset: int = 0,
    ) -> tuple[list[EventListItem], int]:
        if start is not None:
            start = as_utc(start).astimezone(timezone.utc)
        if end is not None:
            end = as_utc(end).astimezone(timezone.utc)
        if start is not None and end is not None and end <= start:
            raise BadRequestError("end must be after start")
        events = await self.repo.list_events(user_id, start=start, end=end)
        items: list[EventListItem] = []
        if start is not None and end is not None:
            # Recurring templates: also fetch events that started before the window
            # but recur into it (repo filters by starts_at overlap; expand handles rest).
            for e in events:
                if e.recurrence and e.recurrence != "none":
                    items.extend(expand_recurring_event(e, start, end))
                else:
                    items.append(EventListItem.model_validate(e))
            from app.modules.routines.service import RoutineService

            items.extend(await RoutineService(self.db).expand_for_calendar(user_id, start, end))
        else:
            items = [EventListItem.model_validate(e) for e in events]

        items.sort(key=lambda i: as_utc(i.starts_at))
        if any(i.source_module == _GOOGLE_SOURCE for i in items) and await self._google_read_only(user_id):
            for i in items:
                if i.source_module == _GOOGLE_SOURCE:
                    i.read_only = True
        total = len(items)
        if limit is None:
            return items, total
        return items[offset : offset + limit], total

    async def list_categories(self, user_id: str) -> list[str]:
        """Built-in categories first, then any custom ones the user has created."""
        used = await self.repo.list_categories(user_id)
        return [*DEFAULT_CATEGORIES, *(c for c in used if c not in DEFAULT_CATEGORIES)]

    async def get_event(self, user_id: str, event_id: str, *, lock: bool = False) -> EventResponse:
        event = get_or_404(await self.repo.get_by_id(user_id, event_id, lock=lock), "Event not found")
        resp = EventResponse.model_validate(event)
        if event.source_module == _GOOGLE_SOURCE:
            resp.read_only = await self._google_read_only(user_id)
        return resp

    async def create_event(self, user_id: str, data: EventCreate) -> EventResponse:
        event = await self.repo.create(user_id, data)
        when = event.starts_at.strftime("%Y-%m-%d %H:%M") if event.starts_at else None
        await event_bus.emit(
            self.db,
            EntityCreated(
                event_type=CALENDAR_EVENT_CREATED,
                user_id=user_id,
                entity_id=event.id,
                title=event.title,
                when=when,
                module="calendar",
            ),
        )
        return EventResponse.model_validate(event)

    async def update_event(self, user_id: str, event_id: str, data: EventUpdate) -> EventResponse:
        event = get_or_404(await self.repo.get_by_id(user_id, event_id, lock=True), "Event not found")
        if event.source_module == _GOOGLE_SOURCE:
            # Rejects when read-only; otherwise writes to Google first so a Google
            # failure aborts the request before the local row changes.
            from app.modules.integrations.google_calendar.sync_service import GoogleCalendarSyncService

            await GoogleCalendarSyncService(self.db).push_update(
                user_id, event, data.model_dump(exclude_unset=True)
            )
        updated = await self.repo.update(event, data)
        await self._propagate_to_source(user_id, updated)
        return EventResponse.model_validate(updated)

    async def delete_event(self, user_id: str, event_id: str) -> None:
        event = get_or_404(await self.repo.get_by_id(user_id, event_id, lock=True), "Event not found")
        if event.source_module == _GOOGLE_SOURCE:
            from app.modules.integrations.google_calendar.sync_service import GoogleCalendarSyncService

            await GoogleCalendarSyncService(self.db).push_delete(user_id, event)
        await self._delete_source(user_id, event)
        await self.repo.delete(event)

    async def _google_read_only(self, user_id: str) -> bool:
        from app.modules.integrations.google_calendar.sync_service import GoogleCalendarSyncService

        return await GoogleCalendarSyncService(self.db).is_read_only(user_id)

    async def _propagate_to_source(self, user_id: str, event: CalendarEvent) -> None:
        """Reverse sync: mirror a linked event's edits back to its owning entity.

        Writes at the repository level so it can never loop with the forward
        (source -> calendar) sync.
        """
        if event.source_module != _RUNNING_SOURCE or not event.source_id:
            return
        from app.modules.running.repository import RunningRepository

        race = await RunningRepository(self.db).get_race(user_id, event.source_id)
        if race is None:
            return
        race.name = event.title
        race.race_date = event.starts_at.date()
        race.location = event.location
        await self.db.flush()

    async def _delete_source(self, user_id: str, event: CalendarEvent) -> None:
        """Reverse sync: deleting a linked event deletes its owning entity."""
        if event.source_module != _RUNNING_SOURCE or not event.source_id:
            return
        from app.modules.running.repository import RunningRepository

        repo = RunningRepository(self.db)
        race = await repo.get_race(user_id, event.source_id)
        if race is not None:
            await repo.delete_race(race)
