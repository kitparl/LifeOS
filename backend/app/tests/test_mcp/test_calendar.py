from datetime import date, timedelta
from unittest.mock import AsyncMock

import pytest
from app.core.timezone import safe_zone, utc_now
from app.modules.calendar.models import CalendarEvent
from app.modules.integrations.google_calendar.client import GoogleCalendarClientError
from app.modules.integrations.google_calendar.config import SCOPE_READWRITE, serialize_config
from app.modules.integrations.mcp.auth import Principal
from app.modules.integrations.mcp.config import Cancellation
from app.modules.integrations.mcp.tools.dates import day_window
from app.modules.integrations.models import IntegrationConnection

EVENT = dict(
    idempotency_key="meeting-1",
    title="Dentist",
    starts_at="2027-01-01T13:30:00+05:30",
    ends_at="2027-01-01T14:30:00+05:30",
)
WINDOW = dict(start="2027-01-01T07:00:00Z", end="2027-01-01T10:00:00Z")


async def test_calendar_window_occurrences_and_conflicts(call):
    event = await call("create_event", **EVENT, description="keep")
    assert event["google"] == "not_pushed" and event["starts_at"] == "2027-01-01T08:00:00Z"
    await call("create_event", **{**EVENT, "idempotency_key": "duplicate"}, error="possible_duplicate")
    assert (await call("list_events", **WINDOW, title_contains="den"))["total"] == 1
    assert not (await call("check_availability", **WINDOW))["available"]
    assert len((await call("find_free_slots", **WINDOW, minimum_minutes=60))["intervals"]) == 2
    key = dict(event_id=event["id"], updated_at=event["updated_at"])
    await call("update_event", **key, idempotency_key="change-1", title="Dentist moved", starts_at=WINDOW["start"])
    await call("update_event", **key, idempotency_key="change-2", title="stale", error="conflict_refresh_before_retry")
    assert (await call("get_event", event_id=event["id"]))["description"] == "keep"
    await call("create_event", **{**EVENT, "title": "Daily", "recurrence": "daily", "idempotency_key": "recurring"})
    assert (await call("get_daily_schedule", day="2027-01-02"))["total"] == 1
    await call(
        "create_event",
        idempotency_key="holiday-1",
        title="Holiday",
        all_day=True,
        starts_at="2027-01-02T00:00:00+05:30",
        ends_at="2027-01-02T23:59:59+05:30",
    )
    assert (await call("get_daily_schedule", day="2027-01-02"))["total"] == 2


async def test_cancellation_requires_operator_revision_and_expiry(actor, call):
    row = await call("create_event", **EVENT)
    args = dict(event_id=row["id"], updated_at=row["updated_at"], idempotency_key="cancel-1")
    await call("cancel_event", **args, confirmed=True, error="forbidden")

    def approved(days):
        approval = Cancellation(
            event_id=row["id"], updated_at=row["updated_at"], expires_at=utc_now() + timedelta(days=days)
        )
        return Principal(actor.grant.model_copy(update={"cancellation": approval}), actor.scopes)

    await call("cancel_event", who=approved(-1), **args, error="forbidden")
    await call("cancel_event", who=approved(1), **{**args, "event_id": "other"}, error="forbidden")
    assert (await call("cancel_event", who=approved(1), **args))["cancelled"]
    await call("get_event", event_id=row["id"], error="not_found")


async def test_google_write_guard_failure_and_replay(endpoint, call, monkeypatch):
    async with endpoint.factory.begin() as db:
        event = CalendarEvent(
            user_id="alice",
            title="Original",
            source_module="google_calendar",
            source_id="provider-id",
            starts_at=utc_now(),
        )
        db.add(event)
    row = await call("get_event", event_id=event.id)
    assert row["read_only"]
    args = dict(event_id=row["id"], updated_at=row["updated_at"], title="Updated", idempotency_key="google-1")
    await call("update_event", **args, error="not_found")
    await call("update_google_event", **args, error="forbidden")
    async with endpoint.factory.begin() as db:
        db.add(
            IntegrationConnection(
                user_id="alice",
                provider="google_calendar",
                display_name="Test",
                enabled=True,
                config_json=serialize_config(
                    None, refresh_token="test", scope=SCOPE_READWRITE, sync_direction="two_way"
                ),
            )
        )
    monkeypatch.setattr(
        "app.modules.integrations.google_calendar.oauth.refresh_access_token", AsyncMock(return_value="test")
    )
    patch = AsyncMock(side_effect=GoogleCalendarClientError("failure"))
    monkeypatch.setattr("app.modules.integrations.google_calendar.client.GoogleCalendarClient.patch_event", patch)
    await call("update_google_event", **args, error="sync_failed_reconcile_before_retry")
    assert (await call("get_event", event_id=row["id"]))["title"] == "Original"
    patch.side_effect = None
    result = await call("update_google_event", **args)
    assert result["google"] == "patch_accepted"
    assert await call("update_google_event", **args) == {**result, "replayed": True} and patch.await_count == 2


@pytest.mark.parametrize(
    "bad", [{"start": "2027-01-01T08:00:00"}, {"start": "2027-02-01T00:00Z"}, {"end": "2027-03-01T00:00Z"}]
)
async def test_invalid_dates(call, bad):
    await call("list_events", **{**WINDOW, **bad}, error="invalid_arguments")


@pytest.mark.parametrize(("day", "hours"), [(date(2026, 3, 8), 23), (date(2026, 11, 1), 25)])
def test_daylight_saving(day, hours):
    start, end = day_window(day, safe_zone("America/New_York"))
    assert end - start == timedelta(hours=hours)
