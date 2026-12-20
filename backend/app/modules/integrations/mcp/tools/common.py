"""Rules shared by tools that edit one existing record."""

from typing import Annotated

from pydantic import Field

from ..errors import Refused
from ..registry import Write

# Long enough for real notes, and short enough that a later read is never truncated (see execution.MAX_TEXT).
LongText = Annotated[str, Field(max_length=8000)]


def changes(args: Write, *identifiers: str, clearable: frozenset[str] = frozenset()) -> dict[str, object]:
    """The fields the caller sent. Omitted means unchanged, and only `clearable` ones accept null."""
    fields = args.model_dump(exclude_unset=True, exclude={"idempotency_key", *identifiers})
    if not fields:
        raise Refused("no_changes_given")
    if cleared := [name for name, value in fields.items() if value is None and name not in clearable]:
        raise Refused("field_cannot_be_cleared", *cleared)
    return fields
