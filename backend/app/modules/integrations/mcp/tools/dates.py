import re
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, AwareDatetime, BeforeValidator, Field, Strict
from pydantic_core import PydanticCustomError

from app.core.timezone import local_day_start_utc, utc_now
from app.modules.tasks.due_dates import noon_utc, resolve_due_token

from ..errors import Refused


def in_utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc)


def iso_date(value: object) -> object:
    if isinstance(value, date) or (isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)):
        return value
    raise PydanticCustomError("expected_yyyy_mm_dd", "Expected YYYY-MM-DD")


def iso_timestamp(value: object) -> object:
    if isinstance(value, datetime) or (isinstance(value, str) and re.match(r"\d{4}-\d{2}-\d{2}[Tt]", value)):
        return value
    raise PydanticCustomError("expected_iso_datetime_with_offset", "Expected an ISO datetime with offset")


Instant = Annotated[AwareDatetime, Strict(False), BeforeValidator(iso_timestamp), AfterValidator(in_utc)]
CalendarDate = Annotated[date, Strict(False), BeforeValidator(iso_date)]
Day = CalendarDate | Literal["today", "tomorrow"]
Deadline = Annotated[
    Instant | Day, Field(description="Offset timestamp, YYYY-MM-DD, today or tomorrow in profile timezone")
]


def day_for(value: Day, zone: ZoneInfo) -> date:
    if isinstance(value, date):
        return value
    day = resolve_due_token(value, utc_now().astimezone(zone).date())
    if day is None:
        raise Refused("unknown_day")
    return day


def deadline(value: datetime | Day | None, zone: ZoneInfo) -> datetime | None:
    if value is None or isinstance(value, datetime):
        return value
    day = day_for(value, zone)
    result = noon_utc(day)
    if result.astimezone(zone).date() != day:
        result = in_utc(result.replace(tzinfo=zone))
    if result.astimezone(zone).date() != day:
        raise Refused("day_does_not_exist_in_profile_timezone", "due_date")
    return result


def check_order(first: date | None, last: date | None) -> None:
    if first and last and last < first:
        raise Refused("end_before_start")


def day_range(first: date | None, last: date | None, zone: ZoneInfo) -> tuple[datetime | None, datetime | None]:
    """When the first day starts and when the last one is over, in the profile timezone."""
    check_order(first, last)
    try:
        return (
            local_day_start_utc(first, zone) if first else None,
            local_day_start_utc(last + timedelta(days=1), zone) if last else None,
        )
    except OverflowError:
        raise Refused("day_out_of_range") from None


def day_window(day: date, zone: ZoneInfo, days: int = 1) -> tuple[datetime, datetime]:
    start, end = local_day_start_utc(day, zone), local_day_start_utc(day + timedelta(days=days), zone)
    if start >= end:
        raise Refused("day_does_not_exist_in_profile_timezone", "day")
    return start, end
