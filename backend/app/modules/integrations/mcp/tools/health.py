"""Health days and measurements. Values come from a watch or from the user, never from the assistant."""

from datetime import date, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.record_filter import DateSort
from app.core.timezone import as_utc, utc_now
from app.modules.health.metrics import MEASUREMENT_KINDS, METRIC_BY_KEY, validate_value
from app.modules.health.schemas import (
    HealthRange,
    HealthTodayResponse,
    MeasurementCreate,
    MeasurementKind,
    MeasurementResponse,
    MetricPoint,
)
from app.modules.health.service import HealthService

from ..errors import Refused
from ..registry import Context, Input, Page, Registry, Write, WriteResult
from .dates import CalendarDate, Day, Instant, day_for
from .productivity import Results

MAX_DAYS = 31
Metric = Literal[tuple(METRIC_BY_KEY)]


def bounded(kind: str, name: str) -> Any:
    low, high = MEASUREMENT_KINDS[kind].fields[name]
    return Field(None, ge=low, le=high)


class DayRange(Input):
    start: CalendarDate
    end: CalendarDate
    metrics: list[Metric] | None = Field(
        None, min_length=1, max_length=len(METRIC_BY_KEY), description="Only these metrics. Omit it for all."
    )


class HealthDay(BaseModel):
    day: date
    values: dict[str, int | float]


class Trend(Input):
    metric: Metric
    range: HealthRange = "30d"


class MetricTrend(BaseModel):
    key: str
    label: str
    unit: str
    start: date
    end: date
    points: list[MetricPoint]
    average: float | None
    minimum: float | None
    maximum: float | None


class MeasurementFilter(Page):
    kind: MeasurementKind
    end: CalendarDate | None = Field(None, description="Last day, to reach older readings. Omit it for today.")
    days: int = Field(90, ge=1, le=366, strict=True, description="How many days to look back from end.")
    sort: DateSort = "newest"


class HealthEntry(Write):
    day: Day
    values: dict[Metric, float | None] = Field(
        min_length=1,
        max_length=len(METRIC_BY_KEY),
        description="Names ending in _min are minutes. bed_time_min and wake_time_min count from midnight. Null clears a manual value.",
    )


class SavedDay(WriteResult):
    day: date
    values: dict[str, int | float]


class NewMeasurement(Write):
    kind: MeasurementKind
    measured_at: Instant | None = Field(None, description="Offset timestamp. Omit it for now.")
    systolic: float | None = bounded("blood_pressure", "systolic")
    diastolic: float | None = bounded("blood_pressure", "diastolic")
    pulse: float | None = bounded("blood_pressure", "pulse")
    weight_kg: float | None = bounded("weight", "weight_kg")
    body_fat_pct: float | None = bounded("body_comp", "body_fat_pct")
    muscle_mass_kg: float | None = bounded("body_comp", "muscle_mass_kg")
    bmi: float | None = bounded("body_comp", "bmi")


class SavedMeasurement(WriteResult):
    kind: str
    measured_at: datetime
    values: dict[str, float]


async def get_health_today(ctx: Context, args: Input) -> HealthTodayResponse:
    """Read the latest day's key metrics with 7 and 30 day averages. Check is_today before calling it today. Not medical advice."""
    return await HealthService(ctx.db).get_today(ctx.user_id)


async def list_health_days(ctx: Context, args: DayRange) -> Results[HealthDay]:
    """Read recorded metrics per day for up to 31 days, including sleep, heart, stress and activity. Days without data are left out."""
    if not args.start <= args.end < args.start + timedelta(days=MAX_DAYS):
        raise Refused("range_must_be_1_to_31_days", "start", "end")
    rows = await HealthService(ctx.db).get_days(ctx.user_id, args.start, args.end)
    days = [HealthDay(day=r.day, values=r.values) for r in rows]
    if args.metrics is not None:
        for day in days:
            day.values = {key: value for key, value in day.values.items() if key in args.metrics}
        days = [day for day in days if day.values]
    return Results[HealthDay](items=days, total=len(days))


async def get_health_trend(ctx: Context, args: Trend) -> MetricTrend:
    """Read one metric over 7, 30 or 90 days or a year, with its average, lowest and highest value."""
    series = await HealthService(ctx.db).get_metric_series(ctx.user_id, args.metric, args.range)
    points = [point for point in series.points if point.value is not None]
    return MetricTrend(**series.model_dump(include=MetricTrend.model_fields.keys() - {"points"}), points=points)


async def log_health_day(ctx: Context, args: HealthEntry) -> SavedDay:
    """Save values the user states for one day. They replace what a watch recorded for those metrics. Never estimate a value."""
    day = day_for(args.day, ctx.zone)
    if day > day_for("today", ctx.zone):
        raise Refused("day_in_future", "day")
    invalid = []
    for key, value in args.values.items():
        try:
            validate_value(METRIC_BY_KEY[key], value)
        except ValueError:
            invalid.append(key)
    if invalid:
        raise Refused("value_out_of_range", *invalid)
    saved = await HealthService(ctx.db).upsert_manual_day(ctx.user_id, day, dict(args.values))
    return SavedDay(id=day.isoformat(), day=day, values=saved.values)


async def list_measurements(ctx: Context, args: MeasurementFilter) -> Results[MeasurementResponse]:
    """List blood pressure, weight or body composition readings, newest first by default."""
    today = day_for("today", ctx.zone)
    last = min(args.end or today, today)
    # One extra day, because readings are stored in UTC and the profile day can lag behind it.
    end = last + timedelta(days=1)
    rows = await HealthService(ctx.db).list_measurements(ctx.user_id, args.kind, end - timedelta(days=args.days), end)
    if args.end:
        rows = [row for row in rows if as_utc(row.measured_at).astimezone(ctx.zone).date() <= last]
    if args.sort == "oldest":
        rows.reverse()
    return Results[MeasurementResponse](items=rows[args.offset : args.offset + args.limit], total=len(rows))


async def log_measurement(ctx: Context, args: NewMeasurement) -> SavedMeasurement:
    """Save one reading the user took. blood_pressure needs systolic and diastolic, weight needs weight_kg, body_comp needs at least one of its values. Ask for missing numbers."""
    spec = MEASUREMENT_KINDS[args.kind]
    values = {
        name: value
        for name, value in args.model_dump(exclude={"idempotency_key", "kind", "measured_at"}).items()
        if value is not None
    }
    if unrelated := values.keys() - spec.fields.keys():
        raise Refused("value_does_not_belong_to_this_kind", *sorted(unrelated))
    if missing := [name for name in spec.required if name not in values]:
        raise Refused("value_required", *missing)
    if not values:
        raise Refused("value_required", *spec.fields)
    if args.measured_at and args.measured_at > utc_now():
        raise Refused("time_in_future", "measured_at")
    data = MeasurementCreate(kind=args.kind, measured_at=args.measured_at, values=values)
    saved = await HealthService(ctx.db).add_measurement(ctx.user_id, data)
    return SavedMeasurement(id=saved.id, kind=saved.kind, measured_at=saved.measured_at, values=saved.values)


def register(registry: Registry) -> None:
    for handler in (get_health_today, list_health_days, get_health_trend, list_measurements):
        registry.register(handler, "health", "sensitive_read", "health:read")
    for handler in (log_health_day, log_measurement):
        registry.register(
            handler,
            "health",
            "sensitive_write",
            "health:read",
            "health:write",
            replaces=handler is log_health_day,
        )
