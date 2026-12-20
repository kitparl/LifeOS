"""Filters shared by tools that list records, and rules shared by tools that edit one."""

from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import Field

from app.core.record_filter import RecordFilter, RecordSort

from ..errors import Refused
from ..registry import Page, Write
from .dates import CalendarDate, day_range

# Long enough for real notes, and short enough that a later read is never truncated (see execution.MAX_TEXT).
LongText = Annotated[str, Field(max_length=8000)]
SearchText = Annotated[str, Field(min_length=1, max_length=120)]


class Records(Page):
    """One page of records that have a creation time and text to search."""

    query: SearchText | None = Field(None, description="Phrase to find.")
    created_from: CalendarDate | None = Field(None, description="First creation day.")
    created_to: CalendarDate | None = Field(None, description="Last creation day, included.")
    sort: RecordSort = "updated"

    def record_filter(self, zone: ZoneInfo) -> RecordFilter:
        start, end = day_range(self.created_from, self.created_to, zone)
        return RecordFilter(query=self.query, created_from=start, created_before=end, sort=self.sort)


RECORD_FIELDS = set(Records.model_fields) - set(Page.model_fields)


def changes(args: Write, *identifiers: str, clearable: frozenset[str] = frozenset()) -> dict[str, object]:
    """The fields the caller sent. Omitted means unchanged, and only `clearable` ones accept null."""
    fields = args.model_dump(exclude_unset=True, exclude={"idempotency_key", *identifiers})
    if not fields:
        raise Refused("no_changes_given")
    if cleared := [name for name, value in fields.items() if value is None and name not in clearable]:
        raise Refused("field_cannot_be_cleared", *cleared)
    return fields
