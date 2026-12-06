from datetime import date, datetime, timedelta

from app.modules.routines.models import Routine


def period_is_outside_today(
    start: date | None,
    end: date | None,
    today: date | None = None,
) -> bool:
    """True once the routine's last scheduled date has passed."""
    today = today or date.today()
    return end is not None and end < today


def runs_on(routine: Routine, day: date) -> bool:
    """True when the routine is scheduled on ``day`` (weekday, period bounds, and skip dates)."""
    if routine.start_date and day < routine.start_date:
        return False
    if routine.end_date and day > routine.end_date:
        return False
    if day.isoformat() in routine.skip_dates:
        return False
    return day.weekday() in routine.days_of_week


def routine_has_ended(routine: Routine, local_now: datetime) -> bool:
    """Allow the final scheduled day's overnight blocks to finish."""
    end = routine.end_date
    today = local_now.date()
    if end is None or not period_is_outside_today(routine.start_date, end, today):
        return False
    if today - end == timedelta(days=1) and runs_on(routine, end):
        return not any(block.ends_next_day and local_now.time() < block.end_time for block in routine.blocks)
    return True
