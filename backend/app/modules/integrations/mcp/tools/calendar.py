from datetime import datetime, time, timedelta, tzinfo
from typing import Literal

from pydantic import BaseModel, Field, StrictBool, model_validator
from pydantic_core import PydanticCustomError
from typing_extensions import Self

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.timezone import as_utc, utc_now
from app.modules.calendar.schemas import (
    EventCategory,
    EventCreate,
    EventListItem,
    EventRecurrence,
    EventResponse,
    EventUpdate,
)
from app.modules.calendar.service import CalendarService
from app.modules.integrations.google_calendar.mapping import changed_fields
from app.modules.integrations.google_calendar.sync_service import GoogleCalendarSyncService
from app.modules.routines.service import ROUTINE_SOURCE_MODULE

from ..errors import Candidates, Refused
from ..registry import Context, Input, Page, Registry, Write, WriteResult
from .dates import Day, Instant, day_for, day_window, in_utc

GOOGLE = "google_calendar"


class Window(Input):
    start: Instant
    end: Instant

    @model_validator(mode="after")
    def check_range(self) -> Self:
        if not timedelta() < self.end - self.start <= timedelta(days=32):
            raise PydanticCustomError(
                "interval_must_be_positive_up_to_32_days", "Use a positive interval up to 32 days"
            )
        return self


class ListEvents(Window, Page):
    title_contains: str | None = Field(None, min_length=1, max_length=200)


class Schedule(Page):
    day: Day = "today"


class EventId(Input):
    event_id: str = Field(min_length=1, max_length=36, description="Stored ID, not a virtual occurrence ID")


class Slots(Window):
    minimum_minutes: int = Field(ge=1, le=1440, strict=True)


class Occurrence(BaseModel):
    id: str
    title: str
    starts_at: datetime
    ends_at: datetime | None
    all_day: bool
    category: str
    recurrence: str
    location: str | None
    source_module: str | None
    read_only: bool
    blocks_time: bool = Field(True, description="False for birthdays and Google events shown as free")


class Details(Occurrence):
    description: str | None
    updated_at: datetime
    event_kind: str


class Coverage(BaseModel):
    coverage: str


class Events(Coverage):
    items: list[Occurrence]
    total: int


class Availability(Coverage):
    available: bool
    conflicts: list[Occurrence]
    total: int


class Free(Coverage):
    intervals: list[Window]
    more: bool


class Create(Write):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(None, max_length=8000)
    location: str | None = Field(None, max_length=200)
    starts_at: Instant
    ends_at: Instant
    all_day: StrictBool = False
    category: EventCategory = "personal"
    recurrence: EventRecurrence = "none"
    distinct_from: list[str] = Field(
        default_factory=list,
        max_length=5,
        description="Reviewed same-title event IDs at this instant that are separate.",
    )


class Revision(Write, EventId):
    updated_at: Instant


class Patch(Revision):
    title: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = Field(None, max_length=8000)
    location: str | None = Field(None, max_length=200)
    starts_at: Instant | None = None
    ends_at: Instant | None = None
    all_day: StrictBool | None = None
    category: EventCategory | None = None
    recurrence: EventRecurrence | None = None


class SavedEvent(WriteResult):
    updated_at: datetime
    starts_at: datetime
    ends_at: datetime | None
    all_day: bool
    google: Literal["not_pushed", "patch_accepted", "no_change"]


class Cancelled(WriteResult):
    cancelled: Literal[True] = True


def coverage(ctx: Context) -> str:
    sources = "LifeOS and imported Google events"
    if "lifeos_list_routines" in ctx.allowed:
        sources += " and routine blocks"
    return sources + " only. Excludes other mirrors and calendars. No live Google lookup."


def visible(ctx: Context, event: EventListItem | EventResponse) -> bool:
    return event.source_module in (None, GOOGLE) or (
        event.source_module == ROUTINE_SOURCE_MODULE and "lifeos_list_routines" in ctx.allowed
    )


def blocks_time(event: EventListItem | EventResponse) -> bool:
    return not event.is_free and event.event_kind != "birthday"


async def occurrences(ctx: Context, start: datetime, end: datetime) -> list[Occurrence]:
    events, _ = await CalendarService(ctx.db).list_events(ctx.user_id, start=start, end=end, limit=None)
    rows = []
    for event in events:
        if visible(ctx, event):
            row = Occurrence.model_validate(event, from_attributes=True)
            if event.source_module == ROUTINE_SOURCE_MODULE or event.event_kind == "immutable":
                row.read_only = True
            row.blocks_time = blocks_time(event)
            rows.append(row)
    return rows


async def list_events(ctx: Context, args: ListEvents) -> Events:
    """List visible calendar occurrences in [start,end), up to 32 days. Use the UUID before ':' for recurring templates."""
    rows = await occurrences(ctx, args.start, args.end)
    if args.title_contains:
        rows = [e for e in rows if args.title_contains.casefold() in e.title.casefold()]
    return Events(coverage=coverage(ctx), items=rows[args.offset : args.offset + args.limit], total=len(rows))


async def get_daily_schedule(ctx: Context, args: Schedule) -> Events:
    """List visible events for a local date, today or tomorrow, including recurring occurrences."""
    start, end = day_window(day_for(args.day, ctx.zone), ctx.zone)
    return await list_events(ctx, ListEvents(start=start, end=end, limit=args.limit, offset=args.offset))


async def get_event(ctx: Context, args: EventId) -> Details:
    """Read a stored calendar event or series and its updated_at precondition. Excludes virtual blocks."""
    event = await CalendarService(ctx.db).get_event(ctx.user_id, args.event_id)
    if not visible(ctx, event):
        raise NotFoundError()
    details = Details.model_validate(event, from_attributes=True)
    details.blocks_time = blocks_time(event)
    return details


async def check_availability(ctx: Context, args: Window) -> Availability:
    """Check visible calendar conflicts before writing. Birthdays and events shown as free do not count. Results cover only the named sources."""
    rows = [e for e in await occurrences(ctx, args.start, args.end) if e.blocks_time]
    return Availability(coverage=coverage(ctx), available=not rows, conflicts=rows[:10], total=len(rows))


async def find_free_slots(ctx: Context, args: Slots) -> Free:
    """Find up to 20 gaps in visible calendars. Other all-day events fill the day. Events without duration block their start minute."""
    cursor = args.start
    result = []
    minimum = timedelta(minutes=args.minimum_minutes)
    for item in await occurrences(ctx, args.start, args.end):
        if not item.blocks_time:
            continue
        start = as_utc(item.starts_at)
        end = as_utc(item.ends_at) if item.ends_at else start
        if start - cursor >= minimum:
            result.append(Window(start=cursor, end=start))
        cursor = max(cursor, end if end > start else start + timedelta(minutes=1))
    if args.end - cursor >= minimum:
        result.append(Window(start=cursor, end=args.end))
    return Free(coverage=coverage(ctx), intervals=result[:20], more=len(result) > 20)


def check_times(zone: tzinfo, start: datetime, end: datetime | None, all_day: bool) -> None:
    if not end:
        raise Refused("ends_at_required", "ends_at")
    if end <= start:
        raise Refused("ends_at_must_be_after_starts_at_send_both_to_move", "starts_at", "ends_at")
    if end - start > timedelta(days=366):
        raise Refused("longer_than_366_days", "starts_at", "ends_at")
    if all_day and (start.astimezone(zone).time() != time.min or end.astimezone(zone).time() != time(23, 59, 59)):
        raise Refused("all_day_needs_profile_local_00_00_00_to_23_59_59", "starts_at", "ends_at")


async def check_duplicates(ctx: Context, title: str, start: datetime, exclude: set[str]) -> None:
    matches = [
        e.id
        for e in await occurrences(ctx, start, start + timedelta(seconds=1))
        if as_utc(e.starts_at) == start
        and e.title.strip().casefold() == title.casefold()
        and e.id.split(":")[0] not in exclude
        and e.id not in exclude
    ]
    if matches:
        raise Candidates(matches)


async def create_event(ctx: Context, args: Create) -> SavedEvent:
    """Create a local event after checking availability. Use offsets. All-day spans local 00:00:00 to 23:59:59 inclusive. No Google push."""
    check_times(ctx.zone, args.starts_at, args.ends_at, args.all_day)
    await check_duplicates(ctx, args.title, args.starts_at, set(args.distinct_from))
    data = EventCreate(**args.model_dump(exclude={"idempotency_key", "distinct_from"}))
    event = await CalendarService(ctx.db).create_event(ctx.user_id, data)
    return SavedEvent.model_validate({**event.model_dump(), "google": "not_pushed"})


async def locked(ctx: Context, args: Revision, google: bool = False) -> EventResponse:
    event = await CalendarService(ctx.db).get_event(ctx.user_id, args.event_id, lock=True)
    if event.source_module != (GOOGLE if google else None):
        raise NotFoundError()
    if event.read_only or event.event_kind == "immutable":
        raise ForbiddenError()
    if as_utc(event.updated_at) != args.updated_at:
        raise ConflictError()
    return event


async def edit(ctx: Context, args: Patch, google: bool) -> SavedEvent:
    event = await locked(ctx, args, google)
    fields = args.model_dump(exclude_unset=True, exclude={"event_id", "updated_at", "idempotency_key"})
    if not fields:
        raise Refused("no_changes_given")
    if cleared := [k for k, v in fields.items() if v is None and k not in {"description", "location"}]:
        raise Refused("field_cannot_be_cleared", *cleared)
    if google and (managed := sorted({"category", "recurrence"} & fields.keys())):
        raise Refused("not_editable_on_google_events", *managed)
    if event.event_kind == "birthday" and "recurrence" in fields and args.recurrence != "yearly":
        raise Refused("birthdays_repeat_yearly", "recurrence")
    zone: tzinfo = ctx.zone
    all_day = fields.get("all_day", event.all_day)
    if google and all_day:
        # Callers give profile-local days. Google stores dates, so keep the same days in its calendar's zone.
        zone = await GoogleCalendarSyncService(ctx.db).calendar_zone(ctx.user_id)
        for key in {"starts_at", "ends_at"} & fields.keys():
            fields[key] = in_utc(fields[key].astimezone(ctx.zone).replace(tzinfo=zone))
    start = fields.get("starts_at") or as_utc(event.starts_at)
    end = fields.get("ends_at") or (as_utc(event.ends_at) if event.ends_at else None)
    if {"starts_at", "ends_at", "all_day"} & fields.keys():
        check_times(zone, start, end, all_day)
    if {"title", "starts_at"} & fields.keys():
        await check_duplicates(ctx, args.title or event.title, start, {event.id})
    outcome = "not_pushed" if not google else "patch_accepted" if changed_fields(event, fields) else "no_change"
    saved = await CalendarService(ctx.db).update_event(ctx.user_id, event.id, EventUpdate(**fields))
    return SavedEvent.model_validate({**saved.model_dump(), "google": outcome})


async def update_event(ctx: Context, args: Patch) -> SavedEvent:
    """Patch a native event or entire native series with updated_at. Check availability first. To move an event send both starts_at and ends_at, because an omitted end stays where it is. Null clears description or location."""
    return await edit(ctx, args, False)


async def update_google_event(ctx: Context, args: Patch) -> SavedEvent:
    """Edit a writable Google import through two-way sync. Omit recurrence and category. Only changed fields are sent. A changed field overwrites a newer Google edit of that field that is not imported yet. Reconcile any failure before retry."""
    return await edit(ctx, args, True)


async def cancel_event(ctx: Context, args: Revision) -> Cancelled:
    """Permanently cancel one native nonrecurring event with prior operator approval for its exact ID and revision."""
    approval = ctx.principal.grant.cancellation
    if (
        not approval
        or approval.event_id != args.event_id
        or approval.updated_at != args.updated_at
        or approval.expires_at <= utc_now()
    ):
        raise ForbiddenError()
    event = await locked(ctx, args)
    if event.recurrence != "none":
        raise ForbiddenError()
    await CalendarService(ctx.db).delete_event(ctx.user_id, event.id)
    return Cancelled(id=event.id)


def register(registry: Registry) -> None:
    for handler in (list_events, get_event, get_daily_schedule, check_availability, find_free_slots):
        registry.register(handler, "calendar", "read", "calendar:read")
    registry.register(create_event, "calendar", "write", "calendar:read", "calendar:write", external=True)
    registry.register(update_event, "calendar", "write", "calendar:read", "calendar:write", replaces=True)
    registry.register(
        update_google_event,
        "calendar",
        "sensitive_write",
        "calendar:read",
        "calendar:write",
        "calendar:google_write",
        external=True,
        replaces=True,
    )
    registry.register(cancel_event, "calendar", "destructive", "calendar:read", "calendar:cancel")
