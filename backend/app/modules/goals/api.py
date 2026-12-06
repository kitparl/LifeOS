from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.modules.auth.models import User
from app.modules.goals.schemas import (
    GoalCreate,
    GoalItemCreate,
    GoalItemReorder,
    GoalItemUpdate,
    GoalListItem,
    GoalResponse,
    GoalStatus,
    GoalUpdate,
)
from app.modules.goals.service import GoalService

router = APIRouter(prefix="/goals", tags=["goals"])


@router.get("", response_model=list[GoalListItem])
async def list_goals(
    response: Response,
    status_filter: GoalStatus | None = Query(default=None, alias="status"),
    habit_id: str | None = Query(default=None),
    routine_id: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items, total = await GoalService(db).list_goals(
        user.id, status=status_filter, habit_id=habit_id, routine_id=routine_id, limit=limit, offset=offset
    )
    response.headers["X-Total-Count"] = str(total)
    return items


@router.post("", response_model=GoalResponse, status_code=status.HTTP_201_CREATED)
async def create_goal(
    data: GoalCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await GoalService(db).create_goal(user.id, data)


@router.get("/{goal_id}", response_model=GoalResponse)
async def get_goal(
    goal_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await GoalService(db).get_goal(user.id, goal_id)


@router.patch("/{goal_id}", response_model=GoalResponse)
async def update_goal(
    goal_id: str,
    data: GoalUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await GoalService(db).update_goal(user.id, goal_id, data)


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_goal(
    goal_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await GoalService(db).delete_goal(user.id, goal_id)


@router.post("/{goal_id}/items", response_model=GoalResponse, status_code=status.HTTP_201_CREATED)
async def add_goal_item(
    goal_id: str,
    data: GoalItemCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await GoalService(db).add_item(user.id, goal_id, data)


@router.post("/{goal_id}/items/reorder", response_model=GoalResponse)
async def reorder_goal_items(
    goal_id: str,
    data: GoalItemReorder,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await GoalService(db).reorder_items(user.id, goal_id, data)


@router.patch("/{goal_id}/items/{item_id}", response_model=GoalResponse)
async def update_goal_item(
    goal_id: str,
    item_id: str,
    data: GoalItemUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await GoalService(db).update_item(user.id, goal_id, item_id, data)


@router.delete("/{goal_id}/items/{item_id}", response_model=GoalResponse)
async def delete_goal_item(
    goal_id: str,
    item_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await GoalService(db).delete_item(user.id, goal_id, item_id)


@router.put("/{goal_id}/habits/{habit_id}", response_model=GoalResponse)
async def link_goal_habit(
    goal_id: str,
    habit_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await GoalService(db).link_habit(user.id, goal_id, habit_id)


@router.delete("/{goal_id}/habits/{habit_id}", response_model=GoalResponse)
async def unlink_goal_habit(
    goal_id: str,
    habit_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await GoalService(db).unlink_habit(user.id, goal_id, habit_id)


@router.put("/{goal_id}/routines/{routine_id}", response_model=GoalResponse)
async def link_goal_routine(
    goal_id: str,
    routine_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await GoalService(db).link_routine(user.id, goal_id, routine_id)


@router.delete("/{goal_id}/routines/{routine_id}", response_model=GoalResponse)
async def unlink_goal_routine(
    goal_id: str,
    routine_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await GoalService(db).unlink_routine(user.id, goal_id, routine_id)
