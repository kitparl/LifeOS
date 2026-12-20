"""Exact-name lookup (ignoring case and surrounding spaces) used to spot likely duplicates."""

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute


async def ids_with_name(
    db: AsyncSession, column: InstrumentedAttribute[str], name: str, *conditions: ColumnElement[bool], limit: int = 5
) -> list[str]:
    """Most recently updated first."""
    model = column.class_
    query = select(model.id).where(func.lower(func.trim(column)) == name.strip().lower(), *conditions)
    return list(await db.scalars(query.order_by(model.updated_at.desc()).limit(limit)))
