from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, get_or_404
from app.core.timezone import utc_now
from app.modules.goals.models import Goal, GoalItem
from app.modules.goals.repository import GoalRepository
from app.modules.goals.schemas import (
    GoalCreate,
    GoalItemCreate,
    GoalItemReorder,
    GoalItemResponse,
    GoalItemUpdate,
    GoalListItem,
    GoalProgress,
    GoalResponse,
    GoalUpdate,
    LinkedBrief,
)


def _progress(goal: Goal) -> GoalProgress:
    return GoalProgress(done=sum(1 for i in goal.items if i.is_done), total=len(goal.items))


class GoalService:
    def __init__(self, db: AsyncSession):
        self.repo = GoalRepository(db)

    def _to_list_item(self, goal: Goal) -> GoalListItem:
        return GoalListItem(
            id=goal.id,
            title=goal.title,
            status=goal.status,
            target_date=goal.target_date,
            reward_title=goal.reward_title,
            reward_claimed_at=goal.reward_claimed_at,
            progress=_progress(goal),
            updated_at=goal.updated_at,
        )

    def _to_response(self, goal: Goal) -> GoalResponse:
        return GoalResponse(
            id=goal.id,
            title=goal.title,
            description=goal.description,
            status=goal.status,
            target_date=goal.target_date,
            completed_at=goal.completed_at,
            reward_title=goal.reward_title,
            reward_notes=goal.reward_notes,
            reward_claimed_at=goal.reward_claimed_at,
            progress=_progress(goal),
            items=[GoalItemResponse.model_validate(i) for i in goal.items],
            habits=[LinkedBrief(id=h.id, name=h.name) for h in goal.habits],
            routines=[LinkedBrief(id=r.id, name=r.name) for r in goal.routines],
            created_at=goal.created_at,
            updated_at=goal.updated_at,
        )

    async def _get(self, user_id: str, goal_id: str) -> Goal:
        return get_or_404(await self.repo.get_by_id(user_id, goal_id), "Goal not found")

    @staticmethod
    def _get_item(goal: Goal, item_id: str) -> GoalItem:
        return get_or_404(next((i for i in goal.items if i.id == item_id), None), "Goal item not found")

    async def list_goals(
        self,
        user_id: str,
        *,
        status: str | None,
        habit_id: str | None,
        routine_id: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[GoalListItem], int]:
        goals, total = await self.repo.list_goals(
            user_id, status=status, habit_id=habit_id, routine_id=routine_id, limit=limit, offset=offset
        )
        return [self._to_list_item(g) for g in goals], total

    async def get_goal(self, user_id: str, goal_id: str) -> GoalResponse:
        return self._to_response(await self._get(user_id, goal_id))

    async def title_candidates(self, user_id: str, title: str) -> list[str]:
        return await self.repo.title_candidates(user_id, title)

    async def create_goal(self, user_id: str, data: GoalCreate) -> GoalResponse:
        goal = await self.repo.add(Goal(user_id=user_id, **data.model_dump()))
        return self._to_response(goal)

    async def update_goal(self, user_id: str, goal_id: str, data: GoalUpdate) -> GoalResponse:
        goal = await self._get(user_id, goal_id)
        payload = data.model_dump(exclude_unset=True)
        claimed = payload.pop("reward_claimed", None)
        status = payload.pop("status", None)
        for key, value in payload.items():
            setattr(goal, key, value)
        if status is not None:
            goal.status = status
            goal.completed_at = (goal.completed_at or utc_now()) if status == "completed" else None
            if status != "completed":
                goal.reward_claimed_at = None
        if claimed is not None:
            self._set_claim(goal, claimed, is_done=goal.status == "completed", what="goal")
        return self._to_response(await self.repo.save(goal))

    async def delete_goal(self, user_id: str, goal_id: str) -> None:
        await self.repo.delete(await self._get(user_id, goal_id))

    @staticmethod
    def _set_claim(target: Goal | GoalItem, claimed: bool, *, is_done: bool, what: str) -> None:
        if not claimed:
            target.reward_claimed_at = None
            return
        if not target.reward_title:
            raise BadRequestError(f"This {what} has no reward to claim")
        if not is_done:
            raise BadRequestError(f"Finish the {what} before claiming its reward")
        target.reward_claimed_at = target.reward_claimed_at or utc_now()

    async def add_item(self, user_id: str, goal_id: str, data: GoalItemCreate) -> GoalResponse:
        goal = await self._get(user_id, goal_id)
        next_index = max((i.order_index for i in goal.items), default=-1) + 1
        goal.items.append(GoalItem(order_index=next_index, **data.model_dump()))
        return self._to_response(await self.repo.save(goal))

    async def update_item(self, user_id: str, goal_id: str, item_id: str, data: GoalItemUpdate) -> GoalResponse:
        goal = await self._get(user_id, goal_id)
        item = self._get_item(goal, item_id)
        payload = data.model_dump(exclude_unset=True)
        claimed = payload.pop("reward_claimed", None)
        is_done = payload.pop("is_done", None)
        for key, value in payload.items():
            setattr(item, key, value)
        if is_done is not None:
            item.is_done = is_done
            item.done_at = (item.done_at or utc_now()) if is_done else None
            if not is_done:
                item.reward_claimed_at = None
        if claimed is not None:
            self._set_claim(item, claimed, is_done=item.is_done, what="item")
        return self._to_response(await self.repo.save(goal))

    async def delete_item(self, user_id: str, goal_id: str, item_id: str) -> GoalResponse:
        goal = await self._get(user_id, goal_id)
        goal.items.remove(self._get_item(goal, item_id))
        return self._to_response(await self.repo.save(goal))

    async def reorder_items(self, user_id: str, goal_id: str, data: GoalItemReorder) -> GoalResponse:
        goal = await self._get(user_id, goal_id)
        if sorted(data.item_ids) != sorted(i.id for i in goal.items):
            raise BadRequestError("item_ids must list every item of the goal exactly once")
        position = {item_id: n for n, item_id in enumerate(data.item_ids)}
        for item in goal.items:
            item.order_index = position[item.id]
        return self._to_response(await self.repo.save(goal))

    async def link_habit(self, user_id: str, goal_id: str, habit_id: str) -> GoalResponse:
        goal = await self._get(user_id, goal_id)
        habit = get_or_404(await self.repo.get_habit(user_id, habit_id), "Habit not found")
        if habit not in goal.habits:
            goal.habits.append(habit)
        return self._to_response(await self.repo.save(goal))

    async def unlink_habit(self, user_id: str, goal_id: str, habit_id: str) -> GoalResponse:
        goal = await self._get(user_id, goal_id)
        goal.habits = [h for h in goal.habits if h.id != habit_id]
        return self._to_response(await self.repo.save(goal))

    async def link_routine(self, user_id: str, goal_id: str, routine_id: str) -> GoalResponse:
        goal = await self._get(user_id, goal_id)
        routine = get_or_404(await self.repo.get_routine(user_id, routine_id), "Routine not found")
        if routine not in goal.routines:
            goal.routines.append(routine)
        return self._to_response(await self.repo.save(goal))

    async def unlink_routine(self, user_id: str, goal_id: str, routine_id: str) -> GoalResponse:
        goal = await self._get(user_id, goal_id)
        goal.routines = [r for r in goal.routines if r.id != routine_id]
        return self._to_response(await self.repo.save(goal))
