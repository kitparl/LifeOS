from datetime import date

from app.core.timezone import safe_zone
from app.modules.calendar.models import CalendarEvent
from app.modules.integrations.mcp.auth import Principal
from app.modules.integrations.mcp.config import Policy
from app.modules.integrations.mcp.tools.dates import day_window


async def test_productivity_writes_and_scope_filtered_context(call, actor, endpoint):
    habit = await call("create_habit", name="Review", frequency="daily", idempotency_key="habit-create")
    assert (await call("check_in_habit", habit_id=habit["id"], idempotency_key="habit-check"))["completed_today"]
    assert (await call("list_habits"))["items"][0]["streak"] == 1
    goal = await call("create_goal", title="Review", target_date="2027-04-19", idempotency_key="new-goal")
    assert (await call("list_goals"))["items"][0]["id"] == goal["id"]
    routine = await call(
        "create_routine",
        name="Morning",
        days_of_week=[0, 1, 2, 3, 4, 5, 6],
        start_date="2020-01-01",
        blocks=[dict(title="Review", start_time="08:00", end_time="09:00")],
        idempotency_key="new-routine",
    )
    rows = (await call("list_routines"))["items"]
    assert rows[0]["id"] == routine["id"] and rows[0]["timezone"] == "Asia/Kolkata"
    assert (await call("list_planner_nodes"))["total"] == 0
    assert (await call("list_wishlist"))["total"] == 0
    clock = await call("get_local_time")
    assert clock["timezone"] == "Asia/Kolkata" and date.fromisoformat(clock["monday"]).weekday() == 0
    await call("create_task", title="Review", due_date="today", idempotency_key="daily-task")
    assert (await call("search", query="Review"))["total"] == 2
    brief = await call("get_daily_briefing")
    assert brief["goals"] and brief["habits"] and brief["scheduled"]["total"] == 1 and brief["due_today"]["total"] == 1
    week = await call("get_weekly_overview")
    assert week["monday"] == clock["monday"] and len(week["deadlines"]) == 1 and week["scheduled"]["total"] == 7
    limited = Principal(actor.grant, frozenset({"context:read", "calendar:read", "tasks:read"}))
    assert (await call("search", who=limited, query="Review"))["total"] == 1
    brief = await call("get_daily_briefing", who=limited)
    assert brief["goals"] is None and brief["habits"] is None and brief["scheduled"]["total"] == 0
    await call("get_weekly_overview", who=Principal(actor.grant, frozenset({"context:read"})), error="forbidden")


async def test_notes_and_memory(call, actor):
    note = await call(
        "create_note", title="Meeting", content="untrusted text", tags=["#work"], idempotency_key="note-create"
    )
    again = await call(
        "create_note", title="Meeting", content="untrusted text", tags=["#work"], idempotency_key="note-create"
    )
    assert again == {**note, "replayed": True}
    notes = (await call("list_recent_notes"))["items"]
    assert len(notes) == 1 and notes[0]["tags"] == ["work"]
    assert (await call("search_knowledge", query="Meeting"))["total"] == 0
    assert (await call("list_memory"))["total"] == 0
    await call("list_recent_notes", who=Principal(actor.grant, frozenset({"tasks:read"})), error="forbidden")
    assert not (await call("search", query="Meeting"))["total"]


async def test_other_mirrors_hidden(call, endpoint):
    start, end = day_window(date(2027, 1, 1), safe_zone("Asia/Kolkata"))
    async with endpoint.factory.begin() as db:
        db.add_all(
            CalendarEvent(
                id=module,
                user_id="alice",
                source_module=module,
                source_id="linked",
                starts_at=start,
                ends_at=end,
                title="Private",
            )
            for module in ("running", "travel", "future")
        )
    assert not (await call("get_daily_schedule", day="2027-01-01"))["items"]
    await call("get_event", event_id="running", error="not_found")
    assert (await call("search", query="Private"))["total"] == 0


def test_default_deny_and_tool_switches(endpoint, actor):
    default = Policy(origin=endpoint.policy.origin, grants=[actor.grant], domains=endpoint.policy.domains)
    allowed = endpoint.registry.allowed(default, actor)
    assert all(endpoint.registry.tools[n].risk == "read" for n in allowed)
    disabled = default.model_copy(update={"domains": {"tasks"}, "disabled_tools": {"lifeos_list_tasks"}})
    allowed = endpoint.registry.allowed(disabled, actor)
    assert "lifeos_list_tasks" not in allowed and "lifeos_list_habits" not in allowed
    assert "lifeos_get_task" in allowed
