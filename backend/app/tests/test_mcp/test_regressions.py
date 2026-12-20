"""One section per finding in MCP_REVIEW.md."""

import asyncio
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import httpx
import pytest
from app.core.timezone import utc_now
from app.modules.auth.models import User
from app.modules.calendar.models import CalendarEvent
from app.modules.integrations.google_calendar.config import SCOPE_READWRITE, serialize_config
from app.modules.integrations.mcp.auth import authenticate
from app.modules.integrations.mcp.execution import TRUNCATED
from app.modules.integrations.mcp.models import Audit
from app.modules.integrations.mcp.server import Endpoint, create_endpoint, network
from app.modules.integrations.models import IntegrationConnection
from app.modules.tasks.assignment_service import load_task_for_actor
from app.modules.tasks.schemas import TaskCreate, TaskUpdate
from app.modules.tasks.service import TaskService
from app.tests.conftest import POSTGRES_URL
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI
from sqlalchemy import select, text

from .conftest import ORIGIN
from .test_transport import HEADERS, RPC, claims, oauth_policy, transport

needs_postgres = pytest.mark.skipif(not POSTGRES_URL, reason="row locks need TEST_POSTGRES_URL")


@pytest.fixture
async def google(endpoint, monkeypatch):
    """Store one writable Google import and record what would be sent to Google."""
    patch = AsyncMock()
    monkeypatch.setattr(
        "app.modules.integrations.google_calendar.oauth.refresh_access_token", AsyncMock(return_value="test")
    )
    monkeypatch.setattr("app.modules.integrations.google_calendar.client.GoogleCalendarClient.patch_event", patch)

    async def add(time_zone=None, **fields):
        start = datetime(2027, 1, 4, 9, tzinfo=timezone.utc)
        values = dict(title="Original", description="notes", starts_at=start, ends_at=start + timedelta(hours=1))
        async with endpoint.factory.begin() as db:
            event = CalendarEvent(
                user_id="alice", source_module="google_calendar", source_id="provider-id", **{**values, **fields}
            )
            config = serialize_config(
                None, refresh_token="test", scope=SCOPE_READWRITE, sync_direction="two_way", time_zone=time_zone
            )
            db.add_all(
                [
                    event,
                    IntegrationConnection(
                        user_id="alice",
                        provider="google_calendar",
                        display_name="T",
                        enabled=True,
                        config_json=config,
                    ),
                ]
            )
        return event.id

    add.patch = patch
    return add


# MCP-01


@needs_postgres
@pytest.mark.parametrize("tool", ["update_task", "complete_task", "add_subtask"])
async def test_ui_and_mcp_edits_of_one_task_do_not_deadlock(endpoint, actor, call, tool):
    task = await call("create_task", title="Shared", idempotency_key="create-01")
    arguments = {
        "update_task": dict(task_id=task["id"], version=1, title="From MCP"),
        "complete_task": dict(task_id=task["id"], version=1),
        "add_subtask": dict(parent_id=task["id"], title="Child"),
    }[tool]
    async with endpoint.factory() as db:
        # Stop the UI edit right after its first step. It holds only the task row, while MCP holds its user
        # lock and waits for the task. The rest of the UI edit then inserts rows that reference the user.
        await load_task_for_actor(db, task["id"], "alice", lock=True)
        mcp = asyncio.create_task(
            endpoint.executor.call(actor, "lifeos_" + tool, {**arguments, "idempotency_key": "edit-0001"})
        )
        await _wait_for_blocked_session(endpoint)
        await TaskService(db).update_task("alice", task["id"], TaskUpdate(priority="urgent"))
        await db.commit()
    result = json.loads((await mcp).content[0].text)
    # Both finish. The UI edit raised the version, so a versioned MCP edit is correctly reported as stale.
    assert result.get("error") == (None if tool == "add_subtask" else "conflict_refresh_before_retry")
    assert (await call("get_task", task_id=task["id"]))["priority"] == "urgent"


async def _wait_for_blocked_session(endpoint):
    async with endpoint.factory() as db:
        for _ in range(200):
            blocked = await db.scalar(
                text(
                    "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
                )
            )
            await db.rollback()
            if blocked:
                return
            await asyncio.sleep(0.02)
    raise AssertionError("The MCP call never reached the task lock")


# MCP-03


@needs_postgres
async def test_slow_google_call_does_not_block_other_writes(endpoint, actor, call, google):
    row = await call("get_event", event_id=await google())
    started, release = asyncio.Event(), asyncio.Event()

    async def slow(*_):
        started.set()
        await release.wait()

    google.patch.side_effect = slow
    arguments = dict(event_id=row["id"], updated_at=row["updated_at"], title="New", idempotency_key="google-01")
    edit = asyncio.create_task(endpoint.executor.call(actor, "lifeos_update_google_event", arguments))
    await started.wait()

    async def ui_create():
        async with endpoint.factory.begin() as db:
            await TaskService(db).create_task("alice", TaskCreate(title="From UI"))

    try:
        await asyncio.wait_for(ui_create(), 5)
    finally:
        release.set()
    assert not (await edit).isError


# MCP-04


async def test_check_in_key_cannot_claim_another_day(call, monkeypatch):
    habit = await call("create_habit", name="Meditate", frequency="daily", idempotency_key="habit-new")
    args = dict(habit_id=habit["id"], idempotency_key="checkin-meditate")
    first = await call("check_in_habit", **args)
    assert await call("check_in_habit", **args) == {**first, "replayed": True}
    tomorrow = utc_now() + timedelta(days=1)
    monkeypatch.setattr("app.modules.habits.service.utc_now", lambda: tomorrow)
    monkeypatch.setattr("app.modules.integrations.mcp.tools.dates.utc_now", lambda: tomorrow)
    body = await call("check_in_habit", **args, error="conflict_refresh_before_retry")
    assert body["reason"] == "key_already_used_on_another_day"
    assert (await call("check_in_habit", **{**args, "idempotency_key": "another-key"}))["day"] != first["day"]


# MCP-05


def from_address(endpoint, host):
    app = FastAPI()
    endpoint.install(app)
    return httpx.AsyncClient(base_url=ORIGIN, transport=httpx.ASGITransport(app=app, client=(host, 1)))


async def test_anonymous_flood_does_not_lock_out_an_api_key(endpoint):
    async with endpoint.run():
        seen = set()
        for number in range(5):
            async with from_address(endpoint, f"198.51.100.{number}") as http:
                for _ in range(181):
                    seen.add((await http.post("/mcp", headers={"Authorization": "Bearer los_wrong"})).status_code)
        assert seen == {401, 429}
        async with from_address(endpoint, "203.0.113.9") as http:
            assert (await http.post("/mcp")).status_code == 429
            assert (await http.post("/mcp", headers=HEADERS, json=RPC)).status_code == 200


async def test_recognized_oauth_token_survives_flood_and_revocation_is_immediate(endpoint, monkeypatch):
    service = Endpoint(oauth_policy(), endpoint.registry, endpoint.factory)
    active, introspected = True, []

    async def introspect(url, auth, data):
        introspected.append(data["token"])
        ok = active and data["token"] == "good"
        return httpx.Response(200, json=claims() if ok else {"active": False}, request=httpx.Request("POST", url))

    good = {**HEADERS, "Authorization": "Bearer good"}
    async with service.run(), transport(service) as http:
        monkeypatch.setattr(service.http, "post", introspect)
        assert (await http.post("/mcp", headers=good, json=RPC)).status_code == 200
        while service.global_limit.hit("all"):
            pass
        before = len(introspected)
        assert (await http.post("/mcp", headers={"Authorization": "Bearer random"})).status_code == 429
        assert len(introspected) == before, "A flood must not reach the provider"
        assert (await http.post("/mcp", headers=good, json=RPC)).status_code == 200
        active = False
        assert (await http.post("/mcp", headers=good, json=RPC)).status_code == 401
        assert (await http.post("/mcp", headers=good, json=RPC)).status_code == 429


def test_ipv6_hosts_share_one_network_bucket():
    assert network("2001:db8::1") == network("2001:db8::ffff") != network("2001:db8:0:1::1")
    assert network("::ffff:192.0.2.1") == network("192.0.2.1") != network("::ffff:192.0.2.2")
    assert network("unknown") == "unknown"


# MCP-06


async def test_google_edit_sends_only_changed_fields(call, google):
    row = await call("get_event", event_id=await google())
    args = dict(event_id=row["id"], updated_at=row["updated_at"], description="notes")
    same = await call("update_google_event", **args, idempotency_key="google-01")
    assert same["google"] == "no_change" and not google.patch.await_count
    args["updated_at"] = same["updated_at"]
    saved = await call("update_google_event", **args, title="Renamed", idempotency_key="google-02")
    assert saved["google"] == "patch_accepted"
    assert google.patch.await_args.args[-1] == {"summary": "Renamed"}


# MCP-07


@pytest.mark.parametrize("profile", ["UTC", "Asia/Kolkata", "America/New_York", "Pacific/Auckland"])
async def test_all_day_google_move_keeps_the_requested_day(endpoint, call, google, profile):
    async with endpoint.factory.begin() as db:
        (await db.get(User, "alice")).timezone = profile
    event_id = await google(
        time_zone="Asia/Kolkata",
        all_day=True,
        starts_at=datetime(2027, 1, 4, 18, 30, tzinfo=timezone.utc),
        ends_at=datetime(2027, 1, 5, 18, 29, 59, tzinfo=timezone.utc),
    )
    row = await call("get_event", event_id=event_id)
    offset = {"UTC": "+00:00", "Asia/Kolkata": "+05:30", "America/New_York": "-05:00", "Pacific/Auckland": "+13:00"}
    saved = await call(
        "update_google_event",
        event_id=event_id,
        updated_at=row["updated_at"],
        starts_at="2027-01-07T00:00:00" + offset[profile],
        ends_at="2027-01-07T23:59:59" + offset[profile],
        idempotency_key="google-01",
    )
    body = google.patch.await_args.args[-1]
    assert (body["start"]["date"], body["end"]["date"]) == ("2027-01-07", "2027-01-08")
    # The same instants the next import will write, so the sync does not see a change.
    assert (saved["starts_at"], saved["ends_at"]) == ("2027-01-06T18:30:00Z", "2027-01-07T18:29:59Z")


# MCP-08


async def test_birthdays_and_free_events_do_not_block_time(endpoint, call):
    day = dict(
        all_day=True,
        starts_at=datetime(2027, 1, 4, 18, 30, tzinfo=timezone.utc),
        ends_at=datetime(2027, 1, 5, 18, 29, 59, tzinfo=timezone.utc),
    )
    window = dict(start="2027-01-05T03:30:00Z", end="2027-01-05T12:30:00Z")
    async with endpoint.factory.begin() as db:
        birthday = CalendarEvent(user_id="alice", title="B", event_kind="birthday", recurrence="yearly", **day)
        free = CalendarEvent(user_id="alice", title="F", source_module="google_calendar", is_free=True, **day)
        db.add_all([birthday, free])
    assert (await call("check_availability", **window))["available"]
    assert len((await call("find_free_slots", **window, minimum_minutes=540))["intervals"]) == 1
    assert [e["blocks_time"] for e in (await call("list_events", **window))["items"]] == [False, False]
    assert (await call("get_event", event_id=birthday.id))["blocks_time"] is False
    async with endpoint.factory.begin() as db:
        db.add(CalendarEvent(user_id="alice", title="Leave", **day))
    assert (await call("check_availability", **window))["total"] == 1
    assert (await call("find_free_slots", **window, minimum_minutes=1))["intervals"] == []


# MCP-09


async def test_errors_explain_what_to_fix(call):
    event = await call(
        "create_event",
        title="Dentist",
        starts_at="2027-01-01T08:00:00Z",
        ends_at="2027-01-01T09:00:00Z",
        idempotency_key="event-01",
    )
    edit = dict(event_id=event["id"], updated_at=event["updated_at"], error="invalid_request")
    cases = [
        (dict(starts_at="2027-01-01T10:30:00Z"), "ends_at_must_be_after_starts_at_send_both_to_move"),
        (dict(all_day=True), "all_day_needs_profile_local_00_00_00_to_23_59_59"),
        (dict(title=None), "field_cannot_be_cleared"),
        ({}, "no_changes_given"),
    ]
    for number, (fields, reason) in enumerate(cases):
        assert (await call("update_event", **edit, **fields, idempotency_key=f"event-1{number}"))["reason"] == reason
    body = await call(
        "list_events", start="2027-01-01T00:00:00Z", end="2027-02-10T00:00:00Z", error="invalid_arguments"
    )
    assert body["reasons"] == ["interval_must_be_positive_up_to_32_days"]
    body = await call("create_task", title="T", idempotency_key="short", secret_value="x", error="invalid_arguments")
    assert body["fields"] == ["idempotency_key"] and "extra_forbidden" in body["reasons"]
    assert "secret_value" not in str(body)


# MCP-11


async def test_same_name_records_need_review(call):
    cases = [
        ("create_habit", dict(name="Read", frequency="daily"), dict(name=" read ")),
        ("create_goal", dict(title="Read"), dict(title="READ")),
        (
            "create_routine",
            dict(
                name="Read",
                days_of_week=[0],
                start_date="2027-01-04",
                blocks=[dict(title="Read", start_time="08:00", end_time="09:00")],
            ),
            dict(name="read"),
        ),
    ]
    for tool, fields, variant in cases:
        first = await call(tool, **fields, idempotency_key="first-key")
        again = {**fields, **variant, "idempotency_key": "second-key"}
        assert (await call(tool, **again, error="possible_duplicate"))["candidate_ids"] == [first["id"]]
        assert (await call(tool, **again, distinct_from=[first["id"]]))["id"] != first["id"]


# MCP-02 and MCP-12


async def test_challenge_lists_scopes(endpoint):
    service = Endpoint(oauth_policy(), endpoint.registry, endpoint.factory)
    async with service.run(), transport(service) as http:
        header = (await http.post("/mcp")).headers["WWW-Authenticate"]
    assert 'scope="tasks:read tasks:write"' in header


@pytest.mark.parametrize(
    ("reply", "rejected"),
    [
        ({"active": False}, ["active"]),
        ({"aud": "https://elsewhere", "exp": 0}, ["aud", "exp"]),
        ({"client_id": "registered-again"}, ["grant"]),
        ({"token_type": None}, ["token_type"]),
        ("not json", ["response"]),
    ],
)
async def test_rejected_tokens_name_the_failed_claims(reply, rejected, caplog):
    if reply == {"active": False} or isinstance(reply, str):
        content = reply
    else:
        content = {k: v for k, v in {**claims(), **reply}.items() if v is not None}
    answer = httpx.Response(200, text=content) if isinstance(content, str) else httpx.Response(200, json=content)
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: answer)) as http:
        assert await authenticate(oauth_policy(), http, "private-token") is None
    assert json.loads(caplog.messages[-1]) == {"event": "mcp_token", "rejected": rejected}
    assert "private-token" not in caplog.text and "elsewhere" not in caplog.text


# MCP-13


def test_unusable_policy_disables_only_mcp(tmp_path, caplog):
    assert create_endpoint(str(tmp_path / "missing.json")) is None
    policy = tmp_path / "policy.json"
    policy.write_text('{"origin": "https://lifeos.example.org", "grants": "private-value"}')
    assert create_endpoint(str(policy)) is None
    grant = dict(user_id="a", client_id="a", key_sha256="1" * 64, expires_at="2099-01-01T00:00:00Z")
    body = dict(origin=ORIGIN, domains=["tasks"], grants=[{**grant, "scopes": ["tasks:read"]}])
    policy.write_text(json.dumps({**body, "disabled_tools": ["lifeos_typo"]}))
    assert create_endpoint(str(policy)) is None
    assert caplog.text.count("MCP is disabled") == 3 and "private-value" not in caplog.text
    policy.write_text(json.dumps(body))
    assert isinstance(create_endpoint(str(policy)), Endpoint)


# MCP-14


async def test_failed_calls_are_audited_without_content(endpoint, call):
    body = await call("get_task", task_id="private-id", error="not_found")
    await call("cancel_event", event_id="x", error="forbidden")
    async with endpoint.factory() as db:
        rows = {row.id: row for row in await db.scalars(select(Audit))}
    assert sorted(r.outcome for r in rows.values()) == ["forbidden", "not_found"]
    row = rows[body["correlation_id"]]
    assert (row.user_id, row.tool, row.operation, row.entity_id) == ("alice", "lifeos_get_task", "read", None)


# MCP-15


def test_audit_cleanup_runs_at_a_fixed_time(endpoint):
    scheduler = AsyncIOScheduler()
    endpoint.schedule(scheduler)
    assert isinstance(scheduler.get_job("mcp_audit_retention").trigger, CronTrigger)


# MCP-16


async def test_nul_is_refused_everywhere(call):
    key = dict(idempotency_key="nul-00001", error="invalid_request")
    for fields in (dict(title="a\x00b"), dict(title="ok", tags=["a\x00"])):
        assert (await call("create_task", **fields, **key))["reason"] == "nul_character_not_allowed"


# MCP-17


async def test_subtasks_are_visible_in_search_and_briefings(endpoint, call):
    parent = await call("create_task", title="Trip", idempotency_key="parent-01")
    child = await call(
        "add_subtask", title="Pay deposit", parent_id=parent["id"], due_date="today", idempotency_key="child-001"
    )
    found = (await call("search_tasks", search="deposit"))["items"]
    assert [(t["id"], t["parent_id"]) for t in found] == [(child["id"], parent["id"])]
    assert (await call("get_daily_briefing"))["due_today"]["total"] == 1
    assert len((await call("get_weekly_overview"))["deadlines"]) == 1
    assert (await call("list_tasks"))["total"] == 1
    assert (await call("list_tasks", include_subtasks=True))["total"] == 2
    async with endpoint.factory.begin() as db:
        await TaskService(db).archive_task("alice", parent["id"])
    assert (await call("get_daily_briefing"))["due_today"]["total"] == 0
    assert (await call("search_tasks", search="deposit", include_archived=True))["total"] == 1


# MCP-18


async def test_large_task_is_shortened_and_the_original_is_safe(endpoint, call):
    async with endpoint.factory.begin() as db:
        task = await TaskService(db).create_task("alice", TaskCreate(title="Big", description="\u0905" * 70000))
    details = await call("get_task", task_id=task.id)
    assert details["description"] == "\u0905" * 8000 + TRUNCATED and details["version"] == 1
    edit = dict(task_id=task.id, version=1, idempotency_key="edit-0001")
    body = await call("update_task", **edit, description="x" + TRUNCATED, error="invalid_request")
    assert body["reason"] == "truncated_text_not_allowed"
    await call("update_task", **edit, title="Renamed")
    async with endpoint.factory() as db:
        assert len((await TaskService(db).get_task("alice", task.id)).description) == 70000


# FR-01 in MCP_FINAL_REVIEW.md


@pytest.mark.parametrize("status", ["completed", "cancelled"])
async def test_subtasks_of_a_finished_task_are_not_open_work(call, status):
    parent = await call("create_task", title="Trip", idempotency_key="parent-01")
    for number, day in enumerate(("2026-01-05", "today")):
        await call(
            "add_subtask",
            title=f"Step {number}",
            parent_id=parent["id"],
            due_date=day,
            idempotency_key=f"child-00{number}",
        )
    before = await call("get_daily_briefing")
    assert (before["overdue"]["total"], before["due_today"]["total"]) == (1, 1)
    done = await call("update_task", task_id=parent["id"], version=1, status=status, idempotency_key="finish-01")
    after = await call("get_daily_briefing")
    assert (after["overdue"]["total"], after["due_today"]["total"]) == (0, 0)
    assert (await call("get_weekly_overview"))["deadlines"] == []
    # Looking for a record still finds it, and reopening the task brings its steps back.
    assert (await call("search_tasks", search="Step"))["total"] == 2
    reopen = dict(task_id=parent["id"], version=done["version"], status="pending", idempotency_key="reopen-01")
    await call("update_task", **reopen)
    assert (await call("get_daily_briefing"))["overdue"]["total"] == 1
