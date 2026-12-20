"""Run log and races. Never returns GPS tracks, photos or certificate links."""

from datetime import date

from pydantic import BaseModel, Field

from app.core.record_filter import DateSort
from app.modules.running.schemas import (
    ChartPoint,
    PersonalBest,
    RaceCreate,
    RaceDistanceType,
    RaceUpdate,
    RunCreate,
    RunListItem,
    RunResponse,
    RunSort,
    RunUpdate,
    ShoeTotal,
)
from app.modules.running.service import SYNCED_RUN_LOCKED_FIELDS, RunningService

from ..errors import Refused, require_distinct
from ..registry import Brief, Context, Input, NamedWrite, Page, Registry, Write
from .common import LongText, changes
from .dates import CalendarDate, Day, check_order, day_for
from .productivity import KEYS, Results, Saved
from .tasks import EntityId


class Days(Page):
    start: CalendarDate | None = Field(None, description="First day.")
    end: CalendarDate | None = Field(None, description="Last day, included.")


class RunFilter(Days):
    shoe: str | None = Field(None, max_length=80)
    sort: RunSort = "newest"


class RunId(Input):
    run_id: EntityId


class NewRun(NamedWrite):
    run_date: Day
    distance_km: float = Field(gt=0, le=500)
    duration_seconds: int = Field(gt=0, le=86400, description="Moving time in seconds, so 32:30 is 1950.")
    weather: str | None = Field(None, max_length=64)
    location: str | None = Field(None, max_length=200)
    shoe: str | None = Field(None, max_length=80)
    notes: LongText | None = None


class RunPatch(Write, RunId):
    run_date: Day | None = None
    distance_km: float | None = Field(None, gt=0, le=500)
    duration_seconds: int | None = Field(None, gt=0, le=86400)
    weather: str | None = Field(None, max_length=64)
    location: str | None = Field(None, max_length=200)
    shoe: str | None = Field(None, max_length=80)
    notes: LongText | None = None


class RunningSummary(BaseModel):
    weekly_km: float
    weekly_goal_km: float
    total_runs: int
    total_km: float
    last_run_date: date | None
    personal_bests: list[PersonalBest]
    shoe_totals: list[ShoeTotal]
    weekly_totals: list[ChartPoint]
    next_event_name: str | None
    next_event_date: date | None


class RaceFilter(Brief, Days):
    upcoming_only: bool = False
    sort: DateSort = "newest"


class Race(BaseModel):
    id: str
    name: str
    race_date: date
    distance_type: str
    distance_km: float | None
    location: str | None
    organizer: str | None
    bib_number: str | None
    finish_time_seconds: int | None
    position: int | None
    medal: bool
    registered: bool
    attended: bool
    skipped: bool
    shoe: str | None
    notes: str | None


class NewRace(NamedWrite):
    name: str = Field(min_length=1, max_length=200)
    race_date: CalendarDate
    distance_type: RaceDistanceType
    distance_km: float | None = Field(None, gt=0, le=500, description="Needed when distance_type is other.")
    location: str | None = Field(None, max_length=200)
    organizer: str | None = Field(None, max_length=200)
    bib_number: str | None = Field(None, max_length=50)
    finish_time_seconds: int | None = Field(None, gt=0, le=86400)
    registered: bool = False
    notes: LongText | None = None


class RacePatch(Write):
    race_id: EntityId
    name: str | None = Field(None, min_length=1, max_length=200)
    race_date: CalendarDate | None = None
    distance_type: RaceDistanceType | None = None
    distance_km: float | None = Field(None, gt=0, le=500)
    location: str | None = Field(None, max_length=200)
    organizer: str | None = Field(None, max_length=200)
    bib_number: str | None = Field(None, max_length=50)
    finish_time_seconds: int | None = Field(None, gt=0, le=86400)
    position: int | None = Field(None, gt=0)
    medal: bool | None = None
    registered: bool | None = None
    attended: bool | None = None
    skipped: bool | None = None
    shoe: str | None = Field(None, max_length=80)
    notes: LongText | None = None


async def list_runs(ctx: Context, args: RunFilter) -> Results[RunListItem]:
    """List runs, newest first by default. Entries with source race are attended races, so read those with list_races."""
    check_order(args.start, args.end)
    items, total = await RunningService(ctx.db).list_runs(ctx.user_id, **args.model_dump())
    return Results[RunListItem](items=items, total=total)


async def get_run(ctx: Context, args: RunId) -> RunResponse:
    """Read one run with its notes. A run with an activity_id was synced from a watch."""
    return await RunningService(ctx.db).get_run(ctx.user_id, args.run_id)


async def get_running_summary(ctx: Context, args: Input) -> RunningSummary:
    """Read weekly distance against the goal, totals, personal bests, shoe mileage and the next race."""
    stats = await RunningService(ctx.db).get_stats(ctx.user_id)
    return RunningSummary.model_validate(stats, from_attributes=True)


async def log_run(ctx: Context, args: NewRun) -> Saved:
    """Log one finished run. Ask for the date, distance or time if any is missing, never estimate them. Other runs on that day are returned as candidates, because the watch may already have synced it."""
    service = RunningService(ctx.db)
    day = day_for(args.run_date, ctx.zone)
    require_distinct(await service.run_candidates(ctx.user_id, day), args.distinct_from)
    data = RunCreate(**args.model_dump(exclude=KEYS | {"run_date"}), run_date=day)
    return Saved(id=(await service.create_run(ctx.user_id, data)).id)


async def update_run(ctx: Context, args: RunPatch) -> Saved:
    """Patch one run. Omit unchanged fields. Date, distance and time of a synced run cannot be edited."""
    service = RunningService(ctx.db)
    fields = changes(args, "run_id", clearable=frozenset({"weather", "location", "shoe", "notes"}))
    if args.run_date is not None:
        fields["run_date"] = day_for(args.run_date, ctx.zone)
    run = await service.get_run(ctx.user_id, args.run_id)
    if run.activity_id and (locked := SYNCED_RUN_LOCKED_FIELDS & fields.keys()):
        raise Refused("synced_field_is_read_only", *sorted(locked))
    return Saved(id=(await service.update_run(ctx.user_id, args.run_id, RunUpdate(**fields))).id)


async def list_races(ctx: Context, args: RaceFilter) -> Results[Race]:
    """List races with registration, result and notes, latest date first by default. For the next race use upcoming_only with sort oldest."""
    check_order(args.start, args.end)
    rows, total = await RunningService(ctx.db).list_races(ctx.user_id, **args.model_dump(exclude={"max_text"}))
    return Results[Race](items=[Race.model_validate(row, from_attributes=True) for row in rows], total=total)


async def create_race(ctx: Context, args: NewRace) -> Saved:
    """Add one race. It also appears in the LifeOS calendar. Ask for the date and distance if they are missing."""
    if args.distance_type == "other" and args.distance_km is None:
        raise Refused("distance_km_required", "distance_km")
    service = RunningService(ctx.db)
    require_distinct(await service.race_name_candidates(ctx.user_id, args.name, args.race_date), args.distinct_from)
    return Saved(id=(await service.create_race(ctx.user_id, RaceCreate(**args.model_dump(exclude=KEYS)))).id)


async def update_race(ctx: Context, args: RacePatch) -> Saved:
    """Patch one race, for example its result. Omit unchanged fields. A finish time marks it attended."""
    fields = changes(
        args,
        "race_id",
        clearable=frozenset(
            {
                "distance_km",
                "location",
                "organizer",
                "bib_number",
                "finish_time_seconds",
                "position",
                "shoe",
                "notes",
            }
        ),
    )
    return Saved(id=(await RunningService(ctx.db).update_race(ctx.user_id, args.race_id, RaceUpdate(**fields))).id)


def register(registry: Registry) -> None:
    for handler in (list_runs, get_run, get_running_summary, list_races):
        registry.register(handler, "running", "read", "running:read")
    for handler in (log_run, update_run, create_race, update_race):
        registry.register(
            handler,
            "running",
            "write",
            "running:read",
            "running:write",
            external=handler is create_race,
            replaces=handler in (update_run, update_race),
        )
