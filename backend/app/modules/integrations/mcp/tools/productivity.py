"""Small productivity capabilities. Never return linked records from other domains."""

from datetime import date, time
from typing import Annotated, Generic, Literal, TypeVar

from fastapi import status
from pydantic import BaseModel, Field

from app.modules.goals.schemas import GoalCreate, GoalListItem, GoalStatus
from app.modules.goals.service import GoalService
from app.modules.habits.schemas import HabitCreate, HabitFrequency, HabitListItem
from app.modules.habits.service import HabitService
from app.modules.planner.schemas import PlannerNodeKind, PlannerNodeResponse
from app.modules.planner.service import PlannerService
from app.modules.routines.schemas import RoutineCreate, RoutineListItem
from app.modules.routines.service import RoutineService
from app.modules.wishlist.schemas import WishlistCreate, WishlistPriority, WishlistStatus, WishlistUpdate
from app.modules.wishlist.service import WishlistService

from ..errors import Refused, require_distinct
from ..registry import Context, Input, NamedWrite, Page, Registry, Write, WriteResult
from .common import RECORD_FIELDS, LongText, Records, SearchText, changes
from .dates import CalendarDate, day_for

Item = TypeVar("Item", bound=BaseModel)
KEYS = {"idempotency_key", "distinct_from"}


class Results(BaseModel, Generic[Item]):
    items: list[Item]
    total: int


class Saved(WriteResult):
    """Minimal receipt for a new record."""


class Active(Page):
    active_only: bool = True


class NewHabit(NamedWrite):
    name: str = Field(min_length=1, max_length=120)
    frequency: HabitFrequency
    description: str | None = Field(None, max_length=4000)


class Checked(WriteResult):
    day: date
    completed_today: bool
    streak: int


class CheckIn(Write):
    habit_id: str = Field(min_length=1, max_length=36)

    async def authorize_replay(self, ctx: Context, saved: BaseModel) -> None:
        # Yesterday's receipt would otherwise claim the habit is done today.
        if isinstance(saved, Checked) and saved.day != day_for("today", ctx.zone):
            raise Refused("key_already_used_on_another_day", "idempotency_key", status_code=status.HTTP_409_CONFLICT)


class GoalFilter(Page):
    status: GoalStatus | None = "active"


class NewGoal(NamedWrite):
    title: str = Field(min_length=1, max_length=200)
    target_date: CalendarDate | None = None
    description: str | None = Field(None, max_length=4000)


class Block(Input):
    title: str = Field(min_length=1, max_length=200)
    start_time: time
    end_time: time


class NewRoutine(NamedWrite):
    name: str = Field(min_length=1, max_length=120)
    days_of_week: list[Annotated[int, Field(ge=0, le=6, strict=True)]] = Field(min_length=1, max_length=7)
    start_date: CalendarDate
    end_date: CalendarDate | None = None
    blocks: list[Block] = Field(min_length=1, max_length=20)


class WishFilter(Records):
    status: Literal["incomplete"] | WishlistStatus | None = None
    category: str | None = Field(None, max_length=32)
    target_year: int | None = Field(None, ge=1900, le=2200)
    priority: WishlistPriority | None = None


class NodeFilter(Page):
    kind: PlannerNodeKind | None = None
    parent_id: str | None = Field(None, min_length=1, max_length=36, description="Only direct children of this node.")
    query: SearchText | None = None


class Wish(BaseModel):
    id: str
    title: str
    category: str
    target_year: int | None
    priority: str
    status: str


class WishId(Input):
    item_id: str = Field(min_length=1, max_length=36)


class WishDetail(Wish):
    description: str | None
    notes: str | None
    achieved_date: date | None


class NewWish(NamedWrite):
    title: str = Field(min_length=1, max_length=200)
    description: LongText | None = None
    category: str = Field("other", min_length=1, max_length=32)
    target_year: int | None = Field(None, ge=1900, le=2200)
    priority: WishlistPriority = "medium"
    notes: LongText | None = None


class WishPatch(Write, WishId):
    title: str | None = Field(None, min_length=1, max_length=200)
    description: LongText | None = None
    category: str | None = Field(None, min_length=1, max_length=32)
    target_year: int | None = Field(None, ge=1900, le=2200)
    achieved_date: CalendarDate | None = None
    status: WishlistStatus | None = None
    priority: WishlistPriority | None = None
    notes: LongText | None = None


async def list_habits(ctx: Context, args: Active) -> Results[HabitListItem]:
    """List habits with period completion and streaks. Active only by default."""
    items, total = await HabitService(ctx.db).list_habits(ctx.user_id, **args.model_dump())
    return Results[HabitListItem](items=items, total=total)


async def create_habit(ctx: Context, args: NewHabit) -> Saved:
    """Create one named habit with an explicit frequency. Check existing habits first."""
    service = HabitService(ctx.db)
    require_distinct(await service.name_candidates(ctx.user_id, args.name), args.distinct_from)
    data = HabitCreate(**args.model_dump(exclude=KEYS))
    return Saved(id=(await service.create_habit(ctx.user_id, data)).id)


async def check_in_habit(ctx: Context, args: CheckIn) -> Checked:
    """Record an explicitly completed habit today in the user's timezone. Do not infer completion from plans."""
    habit = await HabitService(ctx.db).complete_today(ctx.user_id, args.habit_id)
    return Checked(
        id=habit.id, day=day_for("today", ctx.zone), completed_today=habit.completed_today, streak=habit.streak
    )


async def list_goals(ctx: Context, args: GoalFilter) -> Results[GoalListItem]:
    """List goals and checklist progress. Active by default. Null status includes all."""
    items, total = await GoalService(ctx.db).list_goals(
        ctx.user_id, habit_id=None, routine_id=None, **args.model_dump()
    )
    return Results[GoalListItem](items=items, total=total)


async def create_goal(ctx: Context, args: NewGoal) -> Saved:
    """Create one personal goal. Check existing goals first and omit unknown target dates."""
    service = GoalService(ctx.db)
    require_distinct(await service.title_candidates(ctx.user_id, args.title), args.distinct_from)
    data = GoalCreate(**args.model_dump(exclude=KEYS))
    return Saved(id=(await service.create_goal(ctx.user_id, data)).id)


async def list_routines(ctx: Context, args: Active) -> Results[RoutineListItem]:
    """List routine schedules and timezones without linked habit details."""
    items, total = await RoutineService(ctx.db).list_routines(ctx.user_id, **args.model_dump())
    return Results[RoutineListItem](items=items, total=total)


async def create_routine(ctx: Context, args: NewRoutine) -> Saved:
    """Create one weekly routine using profile-local wall times and weekdays 0 (Mon) through 6 (Sun). Check existing routines first."""
    if any(b.start_time.tzinfo or b.end_time.tzinfo for b in args.blocks):
        raise Refused("block_times_must_not_have_an_offset", "blocks")
    service = RoutineService(ctx.db)
    require_distinct(await service.name_candidates(ctx.user_id, args.name), args.distinct_from)
    data = RoutineCreate(**args.model_dump(exclude=KEYS), timezone=ctx.zone.key)
    return Saved(id=(await service.create_routine(ctx.user_id, data)).id)


async def list_wishlist(ctx: Context, args: WishFilter) -> Results[Wish]:
    """List personal wishlist summaries without photos, notes or file links."""
    rows, total = await WishlistService(ctx.db).list_items(
        ctx.user_id, **args.model_dump(exclude=RECORD_FIELDS), records=args.record_filter(ctx.zone)
    )
    return Results[Wish](items=[Wish.model_validate(row, from_attributes=True) for row in rows], total=total)


async def get_wishlist_item(ctx: Context, args: WishId) -> WishDetail:
    """Read one wishlist item with its description and notes. Photos stay in the app."""
    item = await WishlistService(ctx.db).get_item(ctx.user_id, args.item_id)
    return WishDetail.model_validate(item, from_attributes=True)


async def create_wishlist_item(ctx: Context, args: NewWish) -> Saved:
    """Add one wishlist item. Check the existing items first and omit an unknown target year."""
    service = WishlistService(ctx.db)
    require_distinct(await service.title_candidates(ctx.user_id, args.title), args.distinct_from)
    data = WishlistCreate(**args.model_dump(exclude=KEYS))
    return Saved(id=(await service.create_item(ctx.user_id, data)).id)


async def update_wishlist_item(ctx: Context, args: WishPatch) -> Saved:
    """Patch one wishlist item. Omit unchanged fields. Set achieved_date together with status completed if the user gives it."""
    fields = changes(args, "item_id", clearable=frozenset({"description", "target_year", "achieved_date", "notes"}))
    item = await WishlistService(ctx.db).update_item(ctx.user_id, args.item_id, WishlistUpdate(**fields))
    return Saved(id=item.id)


async def list_planner_nodes(ctx: Context, args: NodeFilter) -> Results[PlannerNodeResponse]:
    """List planner tree names, kinds and revisions. Does not read diagram content."""
    rows = [
        node
        for node in await PlannerService(ctx.db).list_nodes(ctx.user_id)
        if args.kind in (None, node.kind)
        and args.parent_id in (None, node.parent_id)
        and (args.query is None or args.query.casefold() in node.name.casefold())
    ]
    return Results[PlannerNodeResponse](items=rows[args.offset : args.offset + args.limit], total=len(rows))


def register(registry: Registry) -> None:
    registry.register(list_habits, "habits", "read", "habits:read")
    registry.register(create_habit, "habits", "write", "habits:read", "habits:write", external=True)
    registry.register(check_in_habit, "habits", "write", "habits:read", "habits:write")
    registry.register(list_goals, "goals", "read", "goals:read")
    registry.register(create_goal, "goals", "write", "goals:read", "goals:write")
    registry.register(list_routines, "routines", "read", "routines:read")
    registry.register(create_routine, "routines", "write", "routines:read", "routines:write")
    registry.register(list_wishlist, "wishlist", "read", "wishlist:read")
    registry.register(get_wishlist_item, "wishlist", "read", "wishlist:read")
    registry.register(create_wishlist_item, "wishlist", "write", "wishlist:read", "wishlist:write")
    registry.register(update_wishlist_item, "wishlist", "write", "wishlist:read", "wishlist:write", replaces=True)
    registry.register(list_planner_nodes, "planner", "read", "planner:read")
