"""Assignment lifecycle — append-only history, future multi-assignee ready."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import (
    TASK_ASSIGNED,
    TASK_ASSIGNMENT_ACCEPTED,
    TASK_ASSIGNMENT_CANCELLED,
    TASK_ASSIGNMENT_REJECTED,
    TASK_REASSIGNED,
    EntityCreated,
    event_bus,
)
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    TooManyRequestsError,
    UnprocessableError,
    get_or_404,
)
from app.core.rate_limit import SlidingWindowLimiter
from app.core.timezone import utc_now
from app.modules.auth.repository import UserRepository
from app.modules.tasks.activity_service import ActivityService
from app.modules.tasks.models import ACTIVE_ASSIGNMENT_STATUSES, Task, TaskAssignment
from app.modules.tasks.permissions import TaskPermissions, TaskRole
from app.modules.tasks.repository import TaskRepository

# Per-user limit on assignment mutations (SECURITY-11).
_assign_limiter = SlidingWindowLimiter(limit=30, window_seconds=60.0)


def _check_rate(user_id: str) -> None:
    if not _assign_limiter.hit(user_id):
        raise TooManyRequestsError("Too many assignment actions")


class AssignmentService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.activity = ActivityService(db)
        self.perms = TaskPermissions(db)
        self.auth = UserRepository(db)

    async def get_active(self, task_id: str) -> TaskAssignment | None:
        result = await self.db.execute(
            select(TaskAssignment)
            .where(
                TaskAssignment.task_id == task_id,
                TaskAssignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
            )
            .order_by(TaskAssignment.assigned_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def active_for_tasks(self, task_ids: list[str]) -> dict[str, TaskAssignment]:
        if not task_ids:
            return {}
        rows = await self.db.scalars(
            select(TaskAssignment)
            .where(TaskAssignment.task_id.in_(task_ids), TaskAssignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES))
            .order_by(TaskAssignment.assigned_at.desc(), TaskAssignment.id)
        )
        active: dict[str, TaskAssignment] = {}
        for row in rows:
            active.setdefault(row.task_id, row)
        return active

    async def list_for_task(self, task_id: str) -> list[TaskAssignment]:
        result = await self.db.execute(
            select(TaskAssignment)
            .where(TaskAssignment.task_id == task_id)
            .order_by(TaskAssignment.assigned_at.desc())
        )
        return list(result.scalars().all())

    async def create_self_assignment(self, task: Task, actor_id: str) -> TaskAssignment:
        """Default on create: auto-accepted, no notification."""
        row = TaskAssignment(
            task_id=task.id,
            assignee_user_id=actor_id,
            assigned_by_user_id=actor_id,
            status="accepted",
            assigned_at=utc_now(),
            accepted_at=utc_now(),
        )
        self.db.add(row)
        await self.db.flush()
        await self.activity.log(task.id, actor_id, "assign", field="assignee", new_value=actor_id, metadata={"self": True})
        return row

    async def assign(
        self,
        task: Task,
        actor_id: str,
        *,
        assignee_user_id: str | None = None,
        assignee_username: str | None = None,
        reason: str | None = None,
    ) -> TaskAssignment:
        _check_rate(actor_id)
        await self.perms.require(actor_id, task, "assign")

        if assignee_username:
            user = get_or_404(await self.auth.get_by_username(assignee_username), "Assignee not found")
            assignee_user_id = user.id
        if not assignee_user_id:
            raise UnprocessableError("assignee_user_id or assignee_username required")

        # Self-assign → accepted, no notify
        is_self = assignee_user_id == actor_id
        new_status = "accepted" if is_self else "pending"
        now = utc_now()

        old_active = await self._close_active(task.id, now, new_status="reassigned")

        row = TaskAssignment(
            task_id=task.id,
            assignee_user_id=assignee_user_id,
            assigned_by_user_id=actor_id,
            status=new_status,
            reason=reason,
            assigned_at=now,
            accepted_at=now if is_self else None,
        )
        self.db.add(row)
        await self.db.flush()
        if old_active:
            old_active.superseded_by_id = row.id
            await self.db.flush()

        await self.activity.log(
            task.id,
            actor_id,
            "reassign" if old_active else "assign",
            field="assignee",
            old_value=old_active.assignee_user_id if old_active else None,
            new_value=assignee_user_id,
            metadata={"reason": reason} if reason else None,
        )

        # Notify new assignee (skip self-assign spam)
        if not is_self:
            event_type = TASK_REASSIGNED if old_active else TASK_ASSIGNED
            await event_bus.emit(
                self.db,
                EntityCreated(
                    event_type=event_type,
                    user_id=assignee_user_id,
                    entity_id=task.id,
                    title=task.title,
                    when=row.id,
                    module="tasks",
                ),
            )
        # Always notify previous assignee when someone else takes over (incl. owner take-back)
        if old_active and old_active.assignee_user_id != assignee_user_id:
            await event_bus.emit(
                self.db,
                EntityCreated(
                    event_type=TASK_REASSIGNED,
                    user_id=old_active.assignee_user_id,
                    entity_id=task.id,
                    title=task.title,
                    when="previous",
                    module="tasks",
                ),
            )
        return row

    async def accept(self, task: Task, assignment_id: str, actor_id: str) -> TaskAssignment:
        _check_rate(actor_id)
        row = await self._get_assignment(task.id, assignment_id)
        if row.assignee_user_id != actor_id:
            raise ForbiddenError("Permission denied")
        if row.status != "pending":
            raise ConflictError("Assignment is not pending")
        row.status = "accepted"
        row.accepted_at = utc_now()
        await self.db.flush()
        await self.activity.log(task.id, actor_id, "accept", field="assignment_status", old_value="pending", new_value="accepted")
        await event_bus.emit(
            self.db,
            EntityCreated(
                event_type=TASK_ASSIGNMENT_ACCEPTED,
                user_id=task.user_id,
                entity_id=task.id,
                title=task.title,
                module="tasks",
            ),
        )
        return row

    async def reject(
        self, task: Task, assignment_id: str, actor_id: str, *, reason: str | None = None
    ) -> TaskAssignment:
        _check_rate(actor_id)
        row = await self._get_assignment(task.id, assignment_id)
        if row.assignee_user_id != actor_id:
            raise ForbiddenError("Permission denied")
        if row.status != "pending":
            raise ConflictError("Assignment is not pending")
        now = utc_now()
        row.status = "rejected"
        row.rejected_at = now
        row.reason = reason
        await self.db.flush()
        await self.activity.log(
            task.id,
            actor_id,
            "reject",
            field="assignment_status",
            old_value="pending",
            new_value="rejected",
            metadata={"reason": reason} if reason else None,
        )
        # Fallback: auto-accepted assignment to owner
        fallback = TaskAssignment(
            task_id=task.id,
            assignee_user_id=task.user_id,
            assigned_by_user_id=actor_id,
            status="accepted",
            reason=f"Fallback after rejection: {reason}" if reason else "Fallback after rejection",
            assigned_at=now,
            accepted_at=now,
        )
        self.db.add(fallback)
        row.superseded_by_id = None  # rejected, not superseded by reassign chain
        await self.db.flush()
        await self.activity.log(task.id, actor_id, "assign", field="assignee", new_value=task.user_id, metadata={"fallback": True})
        await event_bus.emit(
            self.db,
            EntityCreated(
                event_type=TASK_ASSIGNMENT_REJECTED,
                user_id=task.user_id,
                entity_id=task.id,
                title=task.title,
                when=reason,
                module="tasks",
            ),
        )
        return row

    async def cancel(self, task: Task, assignment_id: str, actor_id: str) -> TaskAssignment:
        _check_rate(actor_id)
        await self.perms.require(actor_id, task, "assign")
        row = await self._get_assignment(task.id, assignment_id)
        if row.status not in ACTIVE_ASSIGNMENT_STATUSES:
            raise ConflictError("Assignment is not active")
        previous_assignee = row.assignee_user_id
        row.status = "cancelled"
        row.cancelled_at = utc_now()
        await self.db.flush()
        await self.activity.log(task.id, actor_id, "cancel", field="assignment_status", new_value="cancelled")
        # Ensure owner is active assignee
        active = await self.get_active(task.id)
        if active is None:
            await self.create_self_assignment(task, task.user_id)
        # Notify previous assignee (unless they are the owner taking it back themselves)
        if previous_assignee != actor_id:
            await event_bus.emit(
                self.db,
                EntityCreated(
                    event_type=TASK_ASSIGNMENT_CANCELLED,
                    user_id=previous_assignee,
                    entity_id=task.id,
                    title=task.title,
                    module="tasks",
                ),
            )
        return row

    async def mark_completed_for_task(self, task: Task) -> None:
        result = await self.db.execute(
            select(TaskAssignment).where(
                TaskAssignment.task_id == task.id,
                TaskAssignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
            )
        )
        now = utc_now()
        for row in result.scalars().all():
            row.status = "completed"
            row.completed_at = now
        await self.db.flush()

    async def _close_active(self, task_id: str, now: datetime, *, new_status: str) -> TaskAssignment | None:
        active = await self.get_active(task_id)
        if active is None:
            return None
        active.status = new_status
        if new_status == "cancelled":
            active.cancelled_at = now
        await self.db.flush()
        return active

    async def _get_assignment(self, task_id: str, assignment_id: str) -> TaskAssignment:
        result = await self.db.execute(
            select(TaskAssignment).where(
                TaskAssignment.id == assignment_id,
                TaskAssignment.task_id == task_id,
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise NotFoundError("Assignment not found")
        return row


async def load_task_for_actor(db: AsyncSession, task_id: str, user_id: str, *, lock: bool = False) -> Task:
    """Load non-deleted task if actor is owner, assignee, or watcher; else 404."""
    task = get_or_404(await TaskRepository(db).get_by_id_any(task_id, lock=lock), "Task not found")
    if await TaskPermissions(db).resolve_role(user_id, task) == TaskRole.NONE:
        raise NotFoundError("Task not found")
    return task
