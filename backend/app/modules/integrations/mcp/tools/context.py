from datetime import date, datetime, timedelta

from pydantic import BaseModel, Field

from app.core.timezone import utc_now
from app.modules.goals.schemas import GoalListItem
from app.modules.habits.schemas import HabitListItem
from app.modules.search.schemas import SearchResponse
from app.modules.search.service import SearchService
from app.modules.tasks.schemas import TaskListItem
from app.modules.tasks.service import TaskService

from ..registry import Context, Input, Page, Registry
from .calendar import Events, ListEvents, list_events
from .dates import Day, day_for, day_window
from .productivity import Active, GoalFilter, list_goals, list_habits
from .tasks import Filters, Tasks, list_tasks


class LocalTime(BaseModel):
    timezone: str
    now: datetime
    today: date
    tomorrow: date
    monday: date
    next_monday: date


class Briefing(BaseModel):
    clock: LocalTime
    scheduled: Events
    due_today: Tasks
    overdue: Tasks
    goals: list[GoalListItem] | None = None
    habits: list[HabitListItem] | None = None


class Week(Input):
    day: Day = "today"


class Overview(BaseModel):
    monday: date
    timezone: str
    scheduled: Events
    deadlines: list[TaskListItem]
    more_deadlines: bool


class Query(Page):
    query: str = Field(min_length=1, max_length=120)


async def get_local_time(ctx: Context, args: Input) -> LocalTime:
    """Resolve today, tomorrow and ISO week boundaries in the profile timezone before interpreting relative dates."""
    now = utc_now().astimezone(ctx.zone)
    day = now.date()
    monday = day - timedelta(days=day.weekday())
    return LocalTime(
        timezone=ctx.zone.key,
        now=now,
        today=day,
        tomorrow=day + timedelta(days=1),
        monday=monday,
        next_monday=monday + timedelta(days=7),
    )


async def get_daily_briefing(ctx: Context, args: Input) -> Briefing:
    """Summarize today's schedule and open deadlines, overdue work and optional active goals and habits. Each section is capped."""
    start, end = day_window(day_for("today", ctx.zone), ctx.zone)
    result = Briefing(
        clock=await get_local_time(ctx, args),
        scheduled=await list_events(ctx, ListEvents(start=start, end=end)),
        due_today=await list_tasks(
            ctx, Filters(scope="all", due_today=True, incomplete_only=True, include_subtasks=True)
        ),
        overdue=await list_tasks(ctx, Filters(scope="all", overdue=True, include_subtasks=True)),
    )
    if "lifeos_list_goals" in ctx.allowed:
        result.goals = (await list_goals(ctx, GoalFilter(limit=5))).items
    if "lifeos_list_habits" in ctx.allowed:
        result.habits = (await list_habits(ctx, Active(limit=5))).items
    return result


async def get_weekly_overview(ctx: Context, args: Week) -> Overview:
    """Show a local Monday–Sunday week with up to 30 calendar occurrences and 30 open task deadlines."""
    day = day_for(args.day, ctx.zone)
    monday = day - timedelta(days=day.weekday())
    start, end = day_window(monday, ctx.zone, 7)
    scheduled = await list_events(ctx, ListEvents(start=start, end=end, limit=30))
    items, total = await TaskService(ctx.db).list_tasks(
        ctx.user_id, scope="all", incomplete_only=True, due_from=start, due_before=end, limit=30, parent_only=False
    )
    return Overview(
        monday=monday, timezone=ctx.zone.key, scheduled=scheduled, deadlines=items, more_deadlines=total > len(items)
    )


async def search(ctx: Context, args: Query) -> SearchResponse:
    """Search owned tasks plus authorized habits and wishlist. No semantic indexing or private content domains."""
    modules = {"tasks"}
    if "lifeos_list_habits" in ctx.allowed:
        modules.add("habits")
    if "lifeos_list_wishlist" in ctx.allowed:
        modules.add("wishlist")
    return await SearchService(ctx.db).search(ctx.user_id, modules=frozenset(modules), **args.model_dump())


def register(registry: Registry) -> None:
    registry.register(get_local_time, "context", "read", "context:read")
    registry.register(search, "context", "read", "context:read", "tasks:read")
    for handler in (get_daily_briefing, get_weekly_overview):
        registry.register(handler, "context", "read", "context:read", "tasks:read", "calendar:read")
