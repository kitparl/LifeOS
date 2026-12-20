from datetime import date
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import HABIT_CREATED, EntityCreated, event_bus
from app.core.exceptions import get_or_404
from app.core.timezone import safe_zone, utc_now
from app.modules.auth.repository import UserRepository
from app.modules.habits.repository import HabitRepository
from app.modules.habits.schemas import (
    HabitCreate,
    HabitListItem,
    HabitLogResponse,
    HabitResponse,
    HabitStats,
    HabitUpdate,
)
from app.modules.habits.stats import (
    calculate_completion_rate,
    calculate_streak,
    count_missed_periods,
    is_completed_for_period,
)


class HabitService:
    def __init__(self, db: AsyncSession):
        self.repo = HabitRepository(db)
        self.users = UserRepository(db)

    async def _today(self, user_id: str) -> date:
        return utc_now().astimezone(safe_zone(await self.users.get_timezone(user_id), ZoneInfo("UTC"))).date()

    def _build_stats(self, habit, today: date) -> HabitStats:
        recent = sorted(habit.logs, key=lambda entry: entry.log_date, reverse=True)[:90]
        return HabitStats(
            streak=calculate_streak(habit, today),
            completion_rate=calculate_completion_rate(habit, today=today),
            total_logs=len(habit.logs),
            missed_periods=count_missed_periods(habit, today=today),
            recent_logs=[HabitLogResponse.model_validate(entry) for entry in recent],
        )

    def _to_list_item(self, habit, today: date) -> HabitListItem:
        return HabitListItem(
            id=habit.id,
            name=habit.name,
            frequency=habit.frequency,
            is_active=habit.is_active,
            completed_today=is_completed_for_period(habit, today),
            streak=calculate_streak(habit, today),
            completion_rate=calculate_completion_rate(habit, today=today),
            updated_at=habit.updated_at,
        )

    def _to_response(self, habit, today: date) -> HabitResponse:
        stats = self._build_stats(habit, today)
        return HabitResponse(
            id=habit.id,
            name=habit.name,
            description=habit.description,
            frequency=habit.frequency,
            is_active=habit.is_active,
            created_at=habit.created_at,
            updated_at=habit.updated_at,
            completed_today=is_completed_for_period(habit, today),
            streak=stats.streak,
            completion_rate=stats.completion_rate,
            stats=stats,
            logs=stats.recent_logs,
        )

    async def list_habits(
        self, user_id: str, active_only: bool = True, limit: int = 25, offset: int = 0
    ) -> tuple[list[HabitListItem], int]:
        habits, total = await self.repo.list_habits(
            user_id, active_only=active_only, limit=limit, offset=offset
        )
        today = await self._today(user_id)
        return [self._to_list_item(h, today) for h in habits], total

    async def get_habit(self, user_id: str, habit_id: str) -> HabitResponse:
        habit = get_or_404(await self.repo.get_by_id(user_id, habit_id), "Habit not found")
        return self._to_response(habit, await self._today(user_id))

    async def name_candidates(self, user_id: str, name: str) -> list[str]:
        return await self.repo.name_candidates(user_id, name)

    async def create_habit(self, user_id: str, data: HabitCreate) -> HabitResponse:
        habit = await self.repo.create(user_id, data)
        await event_bus.emit(
            self.repo.db,
            EntityCreated(
                event_type=HABIT_CREATED,
                user_id=user_id,
                entity_id=habit.id,
                title=habit.name,
                when=habit.frequency,
                module="habits",
            ),
        )
        return self._to_response(habit, await self._today(user_id))

    async def update_habit(self, user_id: str, habit_id: str, data: HabitUpdate) -> HabitResponse:
        habit = get_or_404(await self.repo.get_by_id(user_id, habit_id), "Habit not found")
        updated = await self.repo.update(habit, data)
        return self._to_response(updated, await self._today(user_id))

    async def delete_habit(self, user_id: str, habit_id: str) -> None:
        habit = get_or_404(await self.repo.get_by_id(user_id, habit_id), "Habit not found")
        await self.repo.delete(habit)

    async def complete_today(self, user_id: str, habit_id: str) -> HabitResponse:
        habit = get_or_404(await self.repo.get_by_id(user_id, habit_id), "Habit not found")
        today = await self._today(user_id)
        await self.repo.complete_today(habit, today)
        return self._to_response(habit, today)

    async def uncomplete_today(self, user_id: str, habit_id: str) -> HabitResponse:
        habit = get_or_404(await self.repo.get_by_id(user_id, habit_id), "Habit not found")
        today = await self._today(user_id)
        await self.repo.uncomplete_today(habit, today)
        return self._to_response(habit, today)
