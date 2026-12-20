from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, new_id
from app.core.timezone import utc_now

EVENT_CATEGORIES = ("personal", "task", "running", "bill", "learning")
EVENT_RECURRENCE = ("none", "daily", "weekly", "monthly", "yearly")
EVENT_KINDS = ("normal", "birthday", "immutable")


class CalendarEvent(Base):
    __tablename__ = "calendar_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    all_day: Mapped[bool] = mapped_column(Boolean, default=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="personal")
    recurrence: Mapped[str] = mapped_column(String(16), nullable=False, default="none")
    # normal | birthday | immutable — birthday implies yearly recurrence + birthday ladder
    event_kind: Mapped[str] = mapped_column(String(16), nullable=False, default="normal")
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # Reusable scheduling linkage: identifies the owning module + entity that this
    # calendar event mirrors (e.g. ("running", <race_id>)). NULL for user-created
    # events. Any future module (tasks, study planner, travel) can integrate via
    # the same (source_module, source_id) contract — see CalendarSyncService.
    source_module: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 255 fits Google Calendar event ids (recurring instances exceed 36 chars).
    source_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Google's "Show me as: Free" (transparency=transparent). Such events do not take up time.
    is_free: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    __table_args__ = (
        Index("ix_calendar_events_source", "user_id", "source_module", "source_id"),
    )
