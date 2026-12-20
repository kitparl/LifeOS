from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.name_match import ids_with_name
from app.core.record_filter import record_order
from app.core.timezone import as_utc, local_day_start_utc, safe_zone, utc_now
from app.modules.auth.repository import UserRepository
from app.modules.tasks.models import ACTIVE_ASSIGNMENT_STATUSES, OPEN_TASK_STATUSES, Task, TaskAssignment
from app.modules.tasks.schemas import TaskCreate, TaskSort, TaskUpdate
from app.modules.tasks.status_utils import normalize_task_status


class TaskRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    def _not_deleted(self):
        return Task.deleted_at.is_(None)

    async def list_tasks(
        self,
        user_id: str,
        status: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        due_today: bool = False,
        has_due_date: bool | None = None,
        overdue: bool = False,
        due_later: bool = False,
        exclude_due_today: bool = False,
        incomplete_only: bool = False,
        search: str | None = None,
        parent_only: bool = True,
        scope: str = "owned",
        include_archived: bool = False,
        limit: int | None = None,
        offset: int = 0,
        due_from: datetime | None = None,
        due_before: datetime | None = None,
        sort: TaskSort = "due",
    ) -> tuple[list[Task], int]:
        q = select(Task).options(selectinload(Task.subtasks)).where(self._not_deleted())
        if not include_archived:
            q = q.where(Task.archived_at.is_(None))
        # Inbox: include subtasks assigned to me; exclude work I already own.
        effective_parent_only = False if scope == "assigned_to_me" else parent_only
        if effective_parent_only:
            q = q.where(Task.parent_id.is_(None))
        elif not parent_only:
            # Archiving or finishing a task leaves its subtasks unchanged, so check the parent too.
            if not include_archived:
                q = q.where(~Task.parent.has(Task.archived_at.is_not(None)))
            if incomplete_only or overdue:
                q = q.where(~Task.parent.has(Task.status.not_in(OPEN_TASK_STATUSES)))

        if scope == "owned":
            q = q.where(Task.user_id == user_id)
        elif scope == "assigned_to_me":
            q = q.join(TaskAssignment, TaskAssignment.task_id == Task.id).where(
                TaskAssignment.assignee_user_id == user_id,
                TaskAssignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
                Task.user_id != user_id,
            )
        elif scope == "all":
            q = q.outerjoin(TaskAssignment, TaskAssignment.task_id == Task.id).where(
                or_(
                    Task.user_id == user_id,
                    (TaskAssignment.assignee_user_id == user_id)
                    & (TaskAssignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES)),
                )
            )
        else:
            q = q.where(Task.user_id == user_id)

        if status:
            q = q.where(Task.status == normalize_task_status(status))
        if priority:
            q = q.where(Task.priority == priority)
        if category:
            q = q.where(Task.category == category)
        if due_today or overdue or due_later or exclude_due_today:
            zone = await self._zone(user_id)
            today_start, today_end = self._today_bounds(zone)
        if due_today:
            q = q.where(
                Task.due_date.is_not(None),
                Task.due_date >= today_start,
                Task.due_date < today_end,
            )
        if due_from is not None:
            q = q.where(Task.due_date >= due_from)
        if due_before is not None:
            q = q.where(Task.due_date < due_before)
        if has_due_date is True:
            q = q.where(Task.due_date.is_not(None))
        elif has_due_date is False:
            q = q.where(Task.due_date.is_(None))
        if overdue:
            q = q.where(
                Task.due_date.is_not(None),
                Task.due_date < today_start,
                Task.status.in_(OPEN_TASK_STATUSES),
            )
        if due_later:
            q = q.where(Task.due_date.is_not(None), Task.due_date >= today_end)
        if exclude_due_today:
            q = q.where(
                or_(
                    Task.due_date.is_(None),
                    Task.due_date < today_start,
                    Task.due_date >= today_end,
                )
            )
        if incomplete_only:
            q = q.where(Task.status.in_(OPEN_TASK_STATUSES))
        if search:
            term = f"%{search.lower()}%"
            q = q.where(or_(Task.title.ilike(term), Task.description.ilike(term)))

        count_q = select(func.count()).select_from(q.order_by(None).distinct().subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        if sort == "due":
            q = q.order_by(Task.due_date.asc().nullslast(), *record_order(Task, "updated"))
        else:
            q = q.order_by(*record_order(Task, sort))
        q = q.distinct()
        if offset:
            q = q.offset(offset)
        if limit is not None:
            q = q.limit(limit)
        result = await self.db.execute(q)
        return list(result.scalars().unique().all()), int(total)

    async def title_candidates(self, user_id: str, title: str, parent_id: str | None) -> list[str]:
        return await ids_with_name(
            self.db, Task.title, title,
            Task.user_id == user_id, Task.parent_id == parent_id, self._not_deleted(),
            Task.archived_at.is_(None), Task.status.in_(OPEN_TASK_STATUSES),
        )

    async def get_by_id(self, user_id: str, task_id: str) -> Task | None:
        """Owner-scoped get (backward compatible)."""
        result = await self.db.execute(
            select(Task)
            .where(Task.id == task_id, Task.user_id == user_id, Task.deleted_at.is_(None))
            .options(selectinload(Task.subtasks))
        )
        return result.scalar_one_or_none()

    async def get_by_id_any(self, task_id: str, *, lock: bool = False) -> Task | None:
        query = (
            select(Task)
            .where(Task.id == task_id, Task.deleted_at.is_(None))
            .options(selectinload(Task.subtasks), selectinload(Task.assignments))
        )
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def create(self, user_id: str, data: TaskCreate) -> Task:
        task = Task(
            user_id=user_id,
            title=data.title,
            description=data.description,
            status=data.status,
            priority=data.priority,
            category=data.category,
            due_date=data.due_date,
            parent_id=data.parent_id,
            recurrence=data.recurrence,
            version=1,
        )
        task.tags = data.tags
        self.db.add(task)
        await self.db.flush()
        await self.db.refresh(task, ["subtasks"])
        return task

    async def update(self, task: Task, data: TaskUpdate) -> Task:
        payload = data.model_dump(exclude_unset=True)
        payload.pop("version", None)
        payload.pop("status_reason", None)
        tags = payload.pop("tags", None)
        status_val = payload.pop("status", None)
        for key, value in payload.items():
            setattr(task, key, value)
        if tags is not None:
            task.tags = tags
        if status_val is not None:
            task.status = status_val
            if status_val == "completed":
                task.completed_at = utc_now()
            elif status_val in ("pending", "in_progress", "hold", "delayed") and task.completed_at:
                task.completed_at = None
        task.version = (task.version or 1) + 1
        await self.db.flush()
        await self.db.refresh(task, ["subtasks"])
        return task

    async def complete(self, task: Task) -> Task:
        task.status = "completed"
        task.completed_at = utc_now()
        task.version = (task.version or 1) + 1
        await self.db.flush()
        await self.db.refresh(task, ["subtasks"])
        return task

    async def soft_delete(self, task: Task) -> None:
        now = utc_now()
        task.deleted_at = now
        task.version = (task.version or 1) + 1
        # Cascade soft-delete subtasks
        result = await self.db.execute(
            select(Task).where(Task.parent_id == task.id, Task.deleted_at.is_(None))
        )
        for sub in result.scalars().all():
            sub.deleted_at = now
        await self.db.flush()

    async def archive(self, task: Task) -> Task:
        task.archived_at = utc_now()
        task.version = (task.version or 1) + 1
        await self.db.flush()
        await self.db.refresh(task, ["subtasks"])
        return task

    async def restore(self, task: Task) -> Task:
        task.archived_at = None
        task.version = (task.version or 1) + 1
        await self.db.flush()
        await self.db.refresh(task, ["subtasks"])
        return task

    async def _zone(self, user_id: str) -> ZoneInfo:
        return safe_zone(await UserRepository(self.db).get_timezone(user_id), ZoneInfo("UTC"))

    @staticmethod
    def _today_bounds(zone: ZoneInfo) -> tuple[datetime, datetime]:
        today = utc_now().astimezone(zone).date()
        return local_day_start_utc(today, zone), local_day_start_utc(today + timedelta(days=1), zone)

    async def get_stats(self, user_id: str) -> tuple[int, int]:
        zone = await self._zone(user_id)
        today_start, today_end = self._today_bounds(zone)
        base = (
            Task.user_id == user_id,
            Task.parent_id.is_(None),
            self._not_deleted(),
            Task.completed_at.is_not(None),
        )

        completed_today = (
            await self.db.execute(
                select(func.count()).select_from(Task).where(
                    *base,
                    Task.completed_at >= today_start,
                    Task.completed_at < today_end,
                )
            )
        ).scalar_one()

        timestamps = await self.db.stream_scalars(
            select(Task.completed_at).where(*base, Task.completed_at < today_end)
            .order_by(Task.completed_at.desc()).execution_options(yield_per=128)
        )
        cursor = today_start.astimezone(zone).date()
        streak = 0
        try:
            async for completed_at in timestamps:
                day = as_utc(completed_at).astimezone(zone).date()
                if streak == 0 and day == cursor - timedelta(days=1):
                    cursor = day
                if day < cursor:
                    break
                if day == cursor:
                    streak += 1
                    cursor -= timedelta(days=1)
        finally:
            await timestamps.close()

        return int(completed_today), streak
