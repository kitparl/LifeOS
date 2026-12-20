from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field

from app.core.exceptions import BadRequestError
from app.modules.tasks.schemas import (
    TaskCreate,
    TaskListItem,
    TaskPriority,
    TaskRecurrence,
    TaskResponse,
    TaskScope,
    TaskStatsResponse,
    TaskStatus,
    TaskUpdate,
)
from app.modules.tasks.service import TaskService

from ..execution import Candidates
from ..registry import Context, Input, Page, Registry, Write
from .dates import Deadline, deadline

EntityId = Annotated[str, Field(min_length=1, max_length=36)]
Title = Annotated[str, Field(min_length=1, max_length=200)]
Tags = Annotated[list[Annotated[str, Field(min_length=1, max_length=64)]], Field(max_length=50)]


class Filters(Page):
    scope: TaskScope = "owned"
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    category: str | None = Field(None, max_length=64)
    incomplete_only: bool = False
    due_today: bool = False
    overdue: bool = False
    include_archived: bool = False


class Query(Filters):
    search: Title


class Tasks(BaseModel):
    items: list[TaskListItem]
    total: int


class TaskId(Input):
    task_id: EntityId


class NewTask(Write):
    title: Title
    description: str | None = Field(None, max_length=8000)
    priority: TaskPriority = "medium"
    category: str | None = Field(None, max_length=64)
    tags: Tags = Field(default_factory=list)
    due_date: Deadline | None = None
    recurrence: TaskRecurrence = "none"
    distinct_from: list[EntityId] = Field(
        default_factory=list,
        max_length=5,
        description="Reviewed same-title candidate IDs that are separate commitments.",
    )


class Subtask(NewTask):
    parent_id: EntityId


class Complete(Write, TaskId):
    version: int = Field(ge=1, strict=True)

    async def authorize_replay(self, ctx: Context) -> None:
        await TaskService(ctx.db).get_task(ctx.user_id, self.task_id)


class Patch(Complete):
    title: Title | None = None
    description: str | None = Field(None, max_length=8000)
    status: TaskStatus | None = None
    status_reason: str | None = Field(None, max_length=500)
    priority: TaskPriority | None = None
    category: str | None = Field(None, max_length=64)
    tags: Tags | None = None
    due_date: Deadline | None = None
    recurrence: TaskRecurrence | None = None


class SavedTask(BaseModel):
    id: str
    version: int
    status: str
    priority: str
    due_date: datetime | None
    parent_id: str | None

    @classmethod
    def of(cls, task: TaskResponse):
        return cls.model_validate(task, from_attributes=True)


async def list_tasks(ctx: Context, args: Filters) -> Tasks:
    """Page through owned or assigned tasks. Today and overdue follow the profile timezone."""
    items, total = await TaskService(ctx.db).list_tasks(ctx.user_id, **args.model_dump())
    return Tasks(items=items, total=total)


async def search_tasks(ctx: Context, args: Query) -> Tasks:
    """Search task titles and descriptions before creating or moving a commitment. Clarify ambiguous matches."""
    return await list_tasks(ctx, args)


async def get_task(ctx: Context, args: TaskId) -> TaskResponse:
    """Read a visible task, its version, permissions, assignment and subtasks before editing."""
    return await TaskService(ctx.db).get_task(ctx.user_id, args.task_id)


async def get_task_summary(ctx: Context, args: Input) -> TaskStatsResponse:
    """Read today's completed count and streak for owned top-level tasks."""
    count, streak = await TaskService(ctx.db).get_stats(ctx.user_id)
    return TaskStatsResponse(completed_today=count, streak_days=streak)


async def create_task(ctx: Context, args: NewTask) -> SavedTask:
    """Capture one explicit commitment. Search first. Omitted priority defaults to medium. Never guess a deadline."""
    service = TaskService(ctx.db)
    parent = args.parent_id if isinstance(args, Subtask) else None
    matches = await service.title_candidates(ctx.user_id, args.title, parent)
    if set(matches) - set(args.distinct_from):
        raise Candidates(matches)
    fields = args.model_dump(exclude={"idempotency_key", "distinct_from", "due_date"})
    data = TaskCreate(**fields, due_date=deadline(args.due_date, ctx.zone))
    return SavedTask.of(await service.create_task(ctx.user_id, data))


async def add_subtask(ctx: Context, args: Subtask) -> SavedTask:
    """Add one explicit subtask under an owned parent. Review matching siblings before retrying."""
    return await create_task(ctx, args)


async def update_task(ctx: Context, args: Patch) -> SavedTask:
    """Patch one task with its current version. Omit unchanged fields. Null clears description, category or due_date. [] clears tags."""
    fields = args.model_dump(exclude_unset=True, exclude={"idempotency_key", "task_id", "version"})
    if (
        not fields
        or ("status_reason" in fields and not args.status)
        or any(v is None and k not in {"description", "category", "due_date"} for k, v in fields.items())
    ):
        raise BadRequestError()
    if "due_date" in fields:
        fields["due_date"] = deadline(args.due_date, ctx.zone)
    data = TaskUpdate(version=args.version, **fields)
    return SavedTask.of(await TaskService(ctx.db).update_task(ctx.user_id, args.task_id, data))


async def complete_task(ctx: Context, args: Complete) -> SavedTask:
    """Complete one task after explicit intent. Use the version from get_task."""
    task = await TaskService(ctx.db).complete_task(ctx.user_id, args.task_id, version=args.version)
    return SavedTask.of(task)


def register(registry: Registry) -> None:
    for handler in (list_tasks, search_tasks, get_task, get_task_summary):
        registry.register(handler, "tasks", "read", "tasks:read")
    for handler in (create_task, add_subtask, update_task, complete_task):
        registry.register(
            handler,
            "tasks",
            "write",
            "tasks:read",
            "tasks:write",
            external=True,
            replaces=handler in (update_task, complete_task),
        )
