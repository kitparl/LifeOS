from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.modules.auth.models import User
from app.modules.calendar.schemas import EventCreate, EventListItem, EventResponse, EventUpdate
from app.modules.calendar.service import CalendarService

router = APIRouter(prefix="/calendar", tags=["calendar"])


@router.get("/events", response_model=list[EventListItem])
async def list_events(
    response: Response,
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
    # When start+end are provided (FullCalendar windowed fetch) all matching events
    # are returned — the caller already scoped the window, so an artificial page cap
    # would silently drop events from the calendar view. Pagination only applies when
    # neither bound is given (unbounded list fallback).
    limit: int | None = Query(default=None, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    effective_limit = None if (start is not None and end is not None) else (limit or 25)
    items, total = await CalendarService(db).list_events(
        user.id, start=start, end=end, limit=effective_limit, offset=offset
    )
    response.headers["X-Total-Count"] = str(total)
    return items


@router.get("/categories", response_model=list[str])
async def list_categories(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await CalendarService(db).list_categories(user.id)


@router.post("/events", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
async def create_event(
    data: EventCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await CalendarService(db).create_event(user.id, data)


@router.get("/events/{event_id}", response_model=EventResponse)
async def get_event(
    event_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await CalendarService(db).get_event(user.id, event_id)


@router.patch("/events/{event_id}", response_model=EventResponse)
async def update_event(
    event_id: str,
    data: EventUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await CalendarService(db).update_event(user.id, event_id, data)


@router.delete("/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_event(
    event_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await CalendarService(db).delete_event(user.id, event_id)
