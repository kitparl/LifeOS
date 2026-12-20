from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.name_match import ids_with_name
from app.core.pagination import Pagination, paginate
from app.modules.goals.models import Goal, GoalItem, goal_habits, goal_routines
from app.modules.habits.models import Habit
from app.modules.routines.models import Routine


class GoalRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    def _base_query(self, user_id: str):
        return select(Goal).where(Goal.user_id == user_id).options(selectinload(Goal.items))

    async def list_goals(
        self,
        user_id: str,
        *,
        status: str | None,
        habit_id: str | None,
        routine_id: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Goal], int]:
        q = self._base_query(user_id)
        if status:
            q = q.where(Goal.status == status)
        if habit_id:
            q = q.where(Goal.id.in_(select(goal_habits.c.goal_id).where(goal_habits.c.habit_id == habit_id)))
        if routine_id:
            q = q.where(Goal.id.in_(select(goal_routines.c.goal_id).where(goal_routines.c.routine_id == routine_id)))
        q = q.order_by(Goal.updated_at.desc())
        return await paginate(self.db, q, Pagination(limit=limit, offset=offset), unique=True)

    async def title_candidates(self, user_id: str, title: str) -> list[str]:
        return await ids_with_name(self.db, Goal.title, title, Goal.user_id == user_id, Goal.status == "active")

    async def get_by_id(self, user_id: str, goal_id: str) -> Goal | None:
        result = await self.db.execute(self._base_query(user_id).where(Goal.id == goal_id))
        return result.scalar_one_or_none()

    async def add(self, goal: Goal) -> Goal:
        self.db.add(goal)
        await self.db.flush()
        await self.db.refresh(goal, ["items", "habits", "routines"])
        return goal

    async def save(self, goal: Goal) -> Goal:
        await self.db.flush()
        await self.db.refresh(goal, ["items", "habits", "routines"])
        return goal

    async def delete(self, goal: Goal) -> None:
        await self.db.delete(goal)
        await self.db.flush()

    async def delete_item(self, item: GoalItem) -> None:
        await self.db.delete(item)
        await self.db.flush()

    async def get_habit(self, user_id: str, habit_id: str) -> Habit | None:
        result = await self.db.execute(select(Habit).where(Habit.id == habit_id, Habit.user_id == user_id))
        return result.scalar_one_or_none()

    async def get_routine(self, user_id: str, routine_id: str) -> Routine | None:
        result = await self.db.execute(select(Routine).where(Routine.id == routine_id, Routine.user_id == user_id))
        return result.scalar_one_or_none()
