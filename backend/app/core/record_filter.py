"""Optional text search, creation time and order shared by lists of personal records."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import ColumnElement, or_
from sqlalchemy.sql import Select

DateSort = Literal["newest", "oldest"]
RecordSort = Literal["updated", "newest", "oldest"]


def contains(text: str, *columns: Any) -> ColumnElement[bool]:
    """Match text in any column, ignoring case. A % or _ in the text is an ordinary character."""
    return or_(*(column.icontains(text, autoescape=True) for column in columns))


def record_order(model: Any, sort: RecordSort) -> tuple[ColumnElement[Any], ...]:
    """The ID comes last, so pages never repeat or skip records that share a timestamp."""
    column = model.updated_at if sort == "updated" else model.created_at
    return (column.asc() if sort == "oldest" else column.desc(), model.id)


@dataclass(frozen=True)
class RecordFilter:
    query: str | None = None
    created_from: datetime | None = None
    created_before: datetime | None = None
    sort: RecordSort = "updated"

    def apply(self, stmt: Select, model: Any, *text_columns: Any) -> Select:
        if self.query:
            stmt = stmt.where(contains(self.query, *text_columns))
        if self.created_from is not None:
            stmt = stmt.where(model.created_at >= self.created_from)
        if self.created_before is not None:
            stmt = stmt.where(model.created_at < self.created_before)
        return stmt.order_by(*record_order(model, self.sort))
