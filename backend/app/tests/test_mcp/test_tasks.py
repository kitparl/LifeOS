import asyncio
import json
from datetime import timedelta

import pytest
from app.core.timezone import utc_now
from app.modules.integrations.mcp.auth import Principal
from app.modules.integrations.mcp.models import Audit, Receipt
from app.modules.integrations.models import IntegrationConnection
from app.modules.integrations.notifications.outbox_models import PendingNotification
from app.modules.integrations.telegram.config import serialize_config
from app.modules.tasks.models import Task, TaskActivityLog, TaskStatusHistory
from app.modules.tasks.schemas import TaskCreate
from app.modules.tasks.service import TaskService
from sqlalchemy import func, select

CREATE = dict(
    title="Invoice",
    idempotency_key="invoice-1",
    due_date="2027-01-04",
    description="private",
    tags=["client"],
    recurrence="weekly",
)


async def test_task_lifecycle_retries_and_notification(endpoint, call, caplog):
    async with endpoint.factory.begin() as db:
        db.add(
            IntegrationConnection(
                user_id="alice",
                provider="telegram",
                display_name="Test",
                enabled=True,
                config_json=serialize_config(bot_token="dummy", chat_id="123"),
            )
        )
    task = await call("create_task", **CREATE)
    assert task["replayed"] is False
    assert await call("create_task", **CREATE) == {**task, "replayed": True}
    assert task["due_date"] == "2027-01-04T12:00:00Z"
    await call("create_task", error="conflict_refresh_before_retry", **{**CREATE, "title": "Other"})
    dup = await call("create_task", error="possible_duplicate", **{**CREATE, "idempotency_key": "invoice-2"})
    assert dup["candidate_ids"] == [task["id"]]
    async with endpoint.factory() as db:
        assert await db.scalar(select(func.count()).select_from(PendingNotification)) == 1
        assert "private" not in (await db.scalar(select(Receipt.result)))
        assert (await db.scalars(select(Audit.outcome).order_by(Audit.created_at))).all() == [
            "ok",
            "replayed",
            "conflict_refresh_before_retry",
            "possible_duplicate",
        ]
    assert "private" not in caplog.text
    distinct = await call(
        "create_task", distinct_from=dup["candidate_ids"], **{**CREATE, "idempotency_key": "invoice-2"}
    )
    assert task["id"] != distinct["id"]
    assert (await call("list_tasks", limit=1))["total"] == 2
    assert (await call("search_tasks", search="private"))["total"] == 2
    identity = {"task_id": task["id"]}
    sub = await call("add_subtask", title="Check address", parent_id=task["id"], idempotency_key="subtask-1")
    assert sub["parent_id"] == task["id"]
    edit = await call(
        "update_task", **identity, version=1, idempotency_key="invoice-patch", due_date=None, priority="urgent", tags=[]
    )
    details = await call("get_task", **identity)
    assert details["description"] == "private" and details["due_date"] is None and details["tags"] == []
    assert details["recurrence"] == "weekly" and details["subtasks"][0]["id"] == sub["id"]
    await call(
        "complete_task", **identity, version=1, idempotency_key="complete-1", error="conflict_refresh_before_retry"
    )
    done = await call("complete_task", **identity, version=edit["version"], idempotency_key="complete-1")
    assert done["status"] == "completed"
    assert (await call("get_task_summary"))["completed_today"] == 1
    async with endpoint.factory() as db:
        assert set(
            await db.scalars(select(TaskStatusHistory.to_status).where(TaskStatusHistory.task_id == task["id"]))
        ) == {"pending", "completed"}
        assert "complete" in (await db.scalars(select(TaskActivityLog.action))).all()


async def test_collaboration_and_scope(endpoint, actor, call):
    async with endpoint.factory.begin() as db:
        service = TaskService(db)
        other = await service.create_task("bob", TaskCreate(title="unrelated"))
        assigned = await service.create_task("bob", TaskCreate(title="shared", assignee_username="alice"))
    await call("get_task", task_id=other.id, error="not_found")
    await call("get_task", user_id="bob", task_id=other.id, error="invalid_arguments")
    await call("create_task", **CREATE, assignee_user_id="bob", error="invalid_arguments")
    await call("add_subtask", **CREATE, parent_id=assigned.id, error="not_found")
    assert (await call("list_tasks", scope="assigned_to_me"))["items"][0]["id"] == assigned.id
    await call(
        "update_task",
        task_id=assigned.id,
        idempotency_key="change-1",
        title="new",
        version=assigned.version,
        error="forbidden",
    )
    await call(
        "update_task", task_id=assigned.id, idempotency_key="change-2", status="in_progress", version=assigned.version
    )
    reader = Principal(actor.grant, frozenset(["tasks:read"]))
    await call("create_task", who=reader, **CREATE, error="forbidden")
    await call("list_memory", who=reader, error="forbidden")
    await call("create_task", who=Principal(actor.grant, frozenset(["tasks:write"])), **CREATE, error="forbidden")


@pytest.mark.parametrize("test_database_url", ["file"], indirect=True)
async def test_concurrent_retries_and_stale_updates(endpoint, actor, call):
    first, second = await asyncio.gather(call("create_task", **CREATE), call("create_task", **CREATE))
    assert first["id"] == second["id"] and {first["replayed"], second["replayed"]} == {True, False}
    edits = await asyncio.gather(
        *(
            endpoint.executor.call(
                actor, "lifeos_update_task", dict(task_id=first["id"], title=title, idempotency_key=title, version=1)
            )
            for title in ("title-one", "title-two")
        )
    )
    assert sum(r.isError for r in edits) == 1
    assert json.loads(next(r for r in edits if r.isError).content[0].text)["error"] == "conflict_refresh_before_retry"
    assert (await call("list_tasks"))["total"] == 1


async def test_rollback_retention_and_redaction(endpoint, call, monkeypatch, caplog):
    async def fail(*args):
        raise RuntimeError("secret-from-exception")

    with monkeypatch.context() as m:
        m.setattr("sqlalchemy.ext.asyncio.AsyncSession.commit", fail)
        await call("create_task", **CREATE, error="internal_error")
    assert "secret-from-exception" not in caplog.text
    async with endpoint.factory() as db:
        for table in (Task, Receipt, TaskStatusHistory):
            assert await db.scalar(select(func.count()).select_from(table)) == 0
        assert (await db.scalars(select(Audit.outcome))).all() == ["internal_error"]
    await call("create_task", **CREATE)
    async with endpoint.factory.begin() as db:
        for row in await db.scalars(select(Audit)):
            row.created_at = utc_now() - timedelta(days=45)
    await endpoint.cleanup()
    async with endpoint.factory() as db:
        assert await db.scalar(select(Audit)) is None and await db.scalar(select(Receipt)) is not None


@pytest.mark.parametrize("bad", ["2027-03-01T00:00:00", "03/01/2027", "1722344321", 1722344321, "2027-02-29"])
async def test_no_ambiguous_deadline(call, bad):
    await call("create_task", **{**CREATE, "due_date": bad}, error="invalid_arguments")


async def test_receipts_cannot_restore_lost_assignment_access(endpoint, call):
    async with endpoint.factory.begin() as db:
        assigned = await TaskService(db).create_task("bob", TaskCreate(title="Shared", assignee_username="alice"))
    args = dict(task_id=assigned.id, version=assigned.version, idempotency_key="complete-once")
    await call("complete_task", **args)
    # Completion closes the active assignment. Return no historical details to a former participant.
    denied = await call("complete_task", **args, error="not_found")
    assert denied["reason"] == "already_saved_but_no_longer_visible"
