"""Trip planning. Never returns photos, journals, map lines or share links, and never calls Google Maps."""

from datetime import date, time
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field
from pydantic_core import PydanticCustomError

from app.core.pagination import Pagination
from app.core.record_filter import DateSort, RecordSort
from app.modules.travel.schemas.common import Lat, Links, Lng, Name, OptLinks, OptText80, OptText120, OptText200
from app.modules.travel.schemas.places import PlaceCategory, PlaceCreate, PlaceStatus
from app.modules.travel.schemas.trips import (
    DayCreate,
    DayOut,
    DayUpdate,
    ItemCreate,
    ItemUpdate,
    TripCreate,
    TripDetail,
    TripStatus,
    TripUpdate,
    check_trip_dates,
)
from app.modules.travel.services.place_service import PlaceService
from app.modules.travel.services.trip_service import TripService

from ..errors import Refused, require_distinct
from ..registry import Brief, Context, Input, NamedWrite, Page, Registry, Write, WriteResult
from .common import LongText, SearchText, changes
from .dates import CalendarDate
from .productivity import KEYS, Results, Saved
from .tasks import EntityId


def wall_time(value: time) -> time:
    if value.tzinfo:
        raise PydanticCustomError("time_must_not_have_an_offset", "Use local time without an offset")
    return value


LocalTime = Annotated[time, AfterValidator(wall_time)]


class TripFilter(Brief, Page):
    status: TripStatus | None = None
    query: SearchText | None = None
    sort: DateSort = Field("newest", description="By start date.")


class Trip(BaseModel):
    id: str
    name: str
    description: str | None
    start_date: date | None
    end_date: date | None
    dates_tentative: bool
    status: str
    notes: str | None


class TripRead(Input):
    trip_id: EntityId
    day_index: int | None = Field(None, ge=0, strict=True, description="Only this day, for long trips. 0 is the first.")


class TripPlace(BaseModel):
    id: str
    name: str
    lat: float
    lng: float
    status: str


class TripRoute(BaseModel):
    mode: str
    distance_m: float
    duration_s: int | None
    is_stale: bool


class TripPlan(BaseModel):
    trip: Trip
    days: list[DayOut]
    places: list[TripPlace]
    route: TripRoute | None


class NewTrip(NamedWrite):
    name: Name
    start_date: CalendarDate | None = None
    end_date: CalendarDate | None = None
    description: LongText | None = None
    notes: LongText | None = None


class TripDay(BaseModel):
    id: str
    day_index: int
    day_date: date | None


class SavedTrip(WriteResult):
    status: str
    days: list[TripDay]

    @classmethod
    def of(cls, plan: TripDetail):
        days = [TripDay.model_validate(day, from_attributes=True) for day in plan.days]
        return cls(id=plan.trip.id, status=plan.trip.status, days=days)


class TripPatch(Write):
    trip_id: EntityId
    name: Name | None = None
    start_date: CalendarDate | None = None
    end_date: CalendarDate | None = None
    dates_tentative: bool | None = None
    description: LongText | None = None
    notes: LongText | None = None


class NewPlace(Input):
    name: Name
    lat: Lat
    lng: Lng
    city: OptText120 = None
    region: OptText120 = None
    country: OptText80 = None
    category: PlaceCategory = "other"


class Stop(Input):
    title: Name
    start_time: LocalTime | None = None
    end_time: LocalTime | None = None
    transport: OptText120 = None
    accommodation: OptText200 = None
    notes: LongText | None = None
    links: Links
    place_id: EntityId | None = None
    place: NewPlace | None = Field(None, description="A new map place. Leave it out if unsure of the coordinates.")


class DayPlan(Write):
    trip_id: EntityId
    day_id: EntityId | None = Field(None, description="Omit it to add a new day at the end of the trip.")
    title: OptText200 = None
    notes: LongText | None = None
    stops: list[Stop] = Field(default_factory=list, max_length=20)


class SavedDayPlan(WriteResult):
    day: DayOut


class StopPatch(Write):
    trip_id: EntityId
    item_id: EntityId
    title: Name | None = None
    start_time: LocalTime | None = None
    end_time: LocalTime | None = None
    transport: OptText120 = None
    accommodation: OptText200 = None
    notes: LongText | None = None
    links: OptLinks = None
    place_id: EntityId | None = None


class PlaceFilter(Brief, Page):
    status: PlaceStatus | None = None
    category: PlaceCategory | None = None
    query: str | None = Field(None, min_length=1, max_length=120)
    tag: str | None = Field(None, min_length=1, max_length=64)
    sort: RecordSort = "updated"


class Place(BaseModel):
    id: str
    name: str
    lat: float
    lng: float
    city: str | None
    region: str | None
    country: str | None
    category: str
    status: str
    notes: str | None
    desired_period: str | None
    estimated_days: int | None
    tags: list[str]


class PlaceToSave(Write, NewPlace):
    status: PlaceStatus = "wishlist"
    notes: LongText | None = None
    desired_period: OptText80 = Field(None, description="Such as October or winter.")
    estimated_days: int | None = Field(None, ge=1, le=365)


class SavedPlace(WriteResult):
    already_saved: bool


def check_dates(start: date | None, end: date | None) -> None:
    try:
        check_trip_dates(start, end)
    except ValueError:
        raise Refused("trip_must_end_after_it_starts_and_last_at_most_120_days", "start_date", "end_date") from None


async def list_trips(ctx: Context, args: TripFilter) -> Results[Trip]:
    """List or search trips with dates and status, latest first by default. Trips without dates then come first."""
    rows, total = await TripService(ctx.db).list_trips(
        ctx.user_id, args.status, Pagination(limit=args.limit, offset=args.offset), args.query, args.sort
    )
    return Results[Trip](items=[Trip.model_validate(row, from_attributes=True) for row in rows], total=total)


async def get_trip(ctx: Context, args: TripRead) -> TripPlan:
    """Read one trip with its days, stops and places. Use day_index if the whole trip is too large."""
    plan = await TripService(ctx.db).detail(ctx.user_id, args.trip_id)
    days = [day for day in plan.days if args.day_index in (None, day.day_index)]
    used = {item.place_id for day in days for item in day.items}
    return TripPlan(
        trip=Trip.model_validate(plan.trip, from_attributes=True),
        days=days,
        places=[
            TripPlace.model_validate(place, from_attributes=True)
            for place in plan.places
            if args.day_index is None or place.id in used
        ],
        route=TripRoute.model_validate(plan.route, from_attributes=True) if plan.route else None,
    )


async def create_trip(ctx: Context, args: NewTrip) -> SavedTrip:
    """Create one draft trip after agreeing the plan with the user. With both dates it gets one empty day per date, to fill with plan_trip_day. The user confirms the trip in the app."""
    check_dates(args.start_date, args.end_date)
    service = TripService(ctx.db)
    require_distinct(await service.name_candidates(ctx.user_id, args.name), args.distinct_from)
    plan = await service.create(ctx.user_id, TripCreate(**args.model_dump(exclude=KEYS)))
    if args.start_date and args.end_date:
        plan = await service.fill_days(ctx.user_id, plan.trip.id)
    return SavedTrip.of(plan)


async def update_trip(ctx: Context, args: TripPatch) -> SavedTrip:
    """Patch a trip's name, dates or notes. Omit unchanged fields. New dates move its days. A shared trip's public page shows the new name, dates and description. A confirmed trip must keep both dates."""
    fields = changes(args, "trip_id", clearable=frozenset({"start_date", "end_date", "description", "notes"}))
    service = TripService(ctx.db)
    trip = (await service.detail(ctx.user_id, args.trip_id)).trip
    check_dates(fields.get("start_date", trip.start_date), fields.get("end_date", trip.end_date))
    return SavedTrip.of(await service.update(ctx.user_id, args.trip_id, TripUpdate(**fields)))


async def plan_trip_day(ctx: Context, args: DayPlan) -> SavedDayPlan:
    """Add stops to the end of one trip day, in order, and optionally set its title or notes. Existing stops stay. Read the trip first to avoid adding a stop twice."""
    service, places = TripService(ctx.db), PlaceService(ctx.db)
    heading = args.model_dump(include={"title", "notes"}, exclude_unset=True)
    if not args.stops and not heading:
        raise Refused("no_changes_given")
    if any(stop.place_id and stop.place for stop in args.stops):
        raise Refused("use_place_id_or_place", "stops")
    if args.day_id is None:
        plan = await service.add_day(ctx.user_id, args.trip_id, DayCreate(**heading))
        day_id = plan.days[-1].id
    else:
        day_id = args.day_id
        plan = await service.update_day(ctx.user_id, args.trip_id, day_id, DayUpdate(**heading))
    for stop in args.stops:
        place_id = stop.place_id
        if stop.place:
            place_id = (await places.get_or_create(ctx.user_id, PlaceCreate(**stop.place.model_dump())))[0].id
        item = ItemCreate(**stop.model_dump(exclude={"place", "place_id"}), day_id=day_id, place_id=place_id)
        plan = await service.add_item(ctx.user_id, args.trip_id, item)
    return SavedDayPlan(id=day_id, day=next(day for day in plan.days if day.id == day_id))


async def update_trip_stop(ctx: Context, args: StopPatch) -> Saved:
    """Patch one stop of a trip day. Omit unchanged fields. Moving or deleting stops is done in the app."""
    clearable = frozenset({"start_time", "end_time", "transport", "accommodation", "notes", "place_id"})
    data = ItemUpdate(**changes(args, "trip_id", "item_id", clearable=clearable))
    await TripService(ctx.db).update_item(ctx.user_id, args.trip_id, args.item_id, data)
    return Saved(id=args.item_id)


async def list_places(ctx: Context, args: PlaceFilter) -> Results[Place]:
    """List saved places, such as the travel wishlist or visited places."""
    rows, total = await PlaceService(ctx.db).list_places(
        ctx.user_id,
        status=args.status,
        category=args.category,
        tag=args.tag,
        q=args.query,
        sort=args.sort,
        pagination=Pagination(limit=args.limit, offset=args.offset),
    )
    return Results[Place](items=[Place.model_validate(row, from_attributes=True) for row in rows], total=total)


async def save_place(ctx: Context, args: PlaceToSave) -> SavedPlace:
    """Save one place with accurate coordinates. If a place is already saved at that spot, it is returned unchanged."""
    data = PlaceCreate(**args.model_dump(exclude={"idempotency_key"}))
    place, created = await PlaceService(ctx.db).get_or_create(ctx.user_id, data)
    return SavedPlace(id=place.id, already_saved=not created)


def register(registry: Registry) -> None:
    for handler in (list_trips, get_trip, list_places):
        registry.register(handler, "travel", "read", "travel:read")
    for handler in (create_trip, update_trip, plan_trip_day, update_trip_stop, save_place):
        registry.register(
            handler,
            "travel",
            "write",
            "travel:read",
            "travel:write",
            external=handler is update_trip,
            replaces=handler in (update_trip, update_trip_stop),
        )
