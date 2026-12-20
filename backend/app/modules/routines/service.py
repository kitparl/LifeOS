from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, get_or_404
from app.core.taxonomy import merge_names
from app.core.timezone import utc_now
from app.modules.calendar.schemas import EventListItem
from app.modules.routines.expiry import routine_has_ended, runs_on
from app.modules.routines.models import ROUTINE_AREAS, ROUTINE_CATEGORIES, Routine
from app.modules.routines.repository import RoutineRepository
from app.modules.routines.schemas import (
    LinkedHabitBrief,
    RoutineBlockResponse,
    RoutineCreate,
    RoutineListItem,
    RoutineResponse,
    RoutineUpdate,
)

ROUTINE_SOURCE_MODULE = "routine"

class RoutineService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = RoutineRepository(db)

    @staticmethod
    def _resolve_tz(name: str) -> ZoneInfo:
        try:
            return ZoneInfo(name)
        except ZoneInfoNotFoundError:
            return ZoneInfo("UTC")

    def _to_list_item(self, routine) -> RoutineListItem:
        return RoutineListItem(
            id=routine.id,
            name=routine.name,
            days_of_week=routine.days_of_week,
            timezone=routine.timezone,
            start_date=getattr(routine, "start_date", None),
            end_date=getattr(routine, "end_date", None),
            is_active=routine.is_active,
            block_count=len(routine.blocks),
            updated_at=routine.updated_at,
        )

    def _block_response(self, block) -> RoutineBlockResponse:
        habits = list(getattr(block, "habits", None) or [])
        return RoutineBlockResponse(
            id=block.id,
            title=block.title,
            start_time=block.start_time,
            end_time=block.end_time,
            area=block.area,
            category=block.category,
            notes=block.notes,
            sort_order=block.sort_order,
            habit_ids=[h.id for h in habits],
            habits=[LinkedHabitBrief(id=h.id, name=h.name) for h in habits],
        )

    def _to_response(self, routine) -> RoutineResponse:
        return RoutineResponse(
            id=routine.id,
            name=routine.name,
            description=routine.description,
            days_of_week=routine.days_of_week,
            timezone=routine.timezone,
            start_date=getattr(routine, "start_date", None),
            end_date=getattr(routine, "end_date", None),
            skip_dates=list(getattr(routine, "skip_dates", []) or []),
            is_active=routine.is_active,
            blocks=[self._block_response(b) for b in routine.blocks],
            created_at=routine.created_at,
            updated_at=routine.updated_at,
        )

    async def list_routines(
        self, user_id: str, active_only: bool = False, limit: int = 25, offset: int = 0
    ) -> tuple[list[RoutineListItem], int]:
        routines, total = await self.repo.list_routines(
            user_id, active_only=active_only, limit=limit, offset=offset
        )
        return [self._to_list_item(r) for r in routines], total

    async def get_routine(self, user_id: str, routine_id: str) -> RoutineResponse:
        routine = get_or_404(await self.repo.get_by_id(user_id, routine_id), "Routine not found")
        return self._to_response(routine)

    async def get_by_block(self, user_id: str, block_id: str) -> RoutineResponse:
        routine = get_or_404(await self.repo.get_by_block_id(user_id, block_id), "Routine block not found")
        return self._to_response(routine)

    def _has_ended(self, routine: Routine, now: datetime, today: date | None = None) -> bool:
        tz = self._resolve_tz(routine.timezone)
        local_now = datetime.combine(today, datetime.min.time(), tzinfo=tz) if today else now.astimezone(tz)
        return routine_has_ended(routine, local_now)

    async def name_candidates(self, user_id: str, name: str) -> list[str]:
        return await self.repo.name_candidates(user_id, name)

    async def create_routine(self, user_id: str, data: RoutineCreate) -> RoutineResponse:
        routine = await self.repo.create(user_id, data)
        routine.is_active = not self._has_ended(routine, utc_now())
        await self.db.flush()
        return self._to_response(routine)

    async def update_routine(self, user_id: str, routine_id: str, data: RoutineUpdate) -> RoutineResponse:
        routine = get_or_404(await self.repo.get_by_id(user_id, routine_id), "Routine not found")
        updated = await self.repo.update(routine, data)
        updated.is_active = bool(updated.is_active) and not self._has_ended(updated, utc_now())
        await self.db.flush()
        return self._to_response(updated)

    async def delete_routine(self, user_id: str, routine_id: str) -> None:
        routine = get_or_404(await self.repo.get_by_id(user_id, routine_id), "Routine not found")
        await self.repo.delete(routine)

    async def list_areas(self, user_id: str) -> list[str]:
        stored = await self.repo.list_area_names(user_id)
        return merge_names(ROUTINE_AREAS, stored)

    async def create_area(self, user_id: str, name: str) -> str:
        clean = name.strip()
        if not clean:
            raise BadRequestError("Area name required")
        await self.repo.ensure_area(user_id, clean)
        return clean

    async def list_categories(self, user_id: str) -> list[str]:
        stored = await self.repo.list_category_names(user_id)
        return merge_names(ROUTINE_CATEGORIES, stored)

    async def create_category(self, user_id: str, name: str) -> str:
        clean = name.strip()
        if not clean:
            raise BadRequestError("Category name required")
        await self.repo.ensure_category(user_id, clean)
        return clean

    async def deactivate_expired(self, today: date | None = None) -> int:
        now = utc_now()
        count = 0
        for routine in await self.repo.list_active_all():
            if self._has_ended(routine, now, today):
                routine.is_active = False
                count += 1
        if count:
            await self.db.flush()
        return count

    async def expand_for_calendar(
        self,
        user_id: str,
        start: datetime | None,
        end: datetime | None,
    ) -> list[EventListItem]:
        """Expand active routine blocks into calendar events for [start, end)."""
        if start is None or end is None:
            return []

        routines = await self.repo.list_routines(user_id, active_only=True, limit=None)
        items: list[EventListItem] = []

        one_day = timedelta(days=1)
        now = utc_now()
        for routine in routines:
            tz = self._resolve_tz(routine.timezone)
            start_bound = routine.start_date or now.astimezone(tz).date()
            # The prior local day may have a block that continues into the window.
            day = max(start.astimezone(tz).date() - one_day, start_bound)
            last = end.astimezone(tz).date()
            while day <= last:
                if runs_on(routine, day):
                    for block in routine.blocks:
                        starts_at = datetime.combine(day, block.start_time, tzinfo=tz)
                        end_day = day + one_day if block.ends_next_day else day
                        ends_at = datetime.combine(end_day, block.end_time, tzinfo=tz)
                        if ends_at <= start or starts_at >= end:
                            continue
                        items.append(
                            EventListItem(
                                id=f"routine:{routine.id}:{block.id}:{day.isoformat()}",
                                title=block.title,
                                starts_at=starts_at,
                                ends_at=ends_at,
                                all_day=False,
                                category=block.category,
                                recurrence="none",
                                event_kind="normal",
                                location=None,
                                source_module=ROUTINE_SOURCE_MODULE,
                                source_id=block.id,
                            )
                        )
                day += one_day

        return items

    async def today_preview(self, user_id: str, limit: int = 8) -> list[tuple[str, str, datetime, str]]:
        """Return today's routine blocks for dashboard (event_id, title, starts_at, routine_id)."""
        routines = await self.repo.list_routines(user_id, active_only=True, limit=None)
        if not routines:
            return []

        # Use the first routine's timezone, else Asia/Kolkata, to define "today".
        tz = self._resolve_tz(routines[0].timezone if routines else "Asia/Kolkata")
        now = datetime.now(tz)
        start = datetime.combine(now.date(), datetime.min.time(), tzinfo=tz)
        end = start + timedelta(days=1)
        items = await self.expand_for_calendar(user_id, start, end)
        ordered = sorted(items, key=lambda i: i.starts_at)[:limit]
        out: list[tuple[str, str, datetime, str]] = []
        for i in ordered:
            # id format: routine:{routine_id}:{block_id}:{date}
            parts = i.id.split(":")
            routine_id = parts[1] if len(parts) >= 2 else ""
            out.append((i.id, i.title, i.starts_at, routine_id))
        return out
