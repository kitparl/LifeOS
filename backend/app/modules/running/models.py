from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    ColumnElement,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    or_,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, new_id
from app.core.timezone import utc_now

SUGGESTED_SHOES: tuple[str, ...] = (
    "Daily trainer",
    "Tempo",
    "Race day",
    "Trail",
)

# Run.origin for a run the user logged by hand. Import-created runs carry their source name instead.
ORIGIN_MANUAL = "manual"

SUGGESTED_ACCREDITATIONS: tuple[str, ...] = (
    "AIMS Certified",
    "AbbottWMM",
    "SheRACES",
)


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    run_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    weather: Mapped[str | None] = mapped_column(String(64), nullable=True)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    shoe: Mapped[str | None] = mapped_column(String(80), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Who created the row: ORIGIN_MANUAL or the import source. Never changes after creation.
    origin: Mapped[str | None] = mapped_column(String(16), nullable=True, default=ORIGIN_MANUAL)
    # Linked activity (activities.id). Set means the run is synced. Plain id: running does not import activities.
    activity_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    start_time_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Wall-clock time including pauses; duration_seconds holds timer (moving) time.
    elapsed_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Values the user typed, kept when a matched activity replaces distance and duration.
    manual_distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    manual_duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


def manual_origin_clause() -> ColumnElement[bool]:
    """Runs the user logged by hand (legacy rows have no origin). Import-created runs are excluded."""
    return or_(Run.origin.is_(None), Run.origin == ORIGIN_MANUAL)


def user_entered_distance_km(run: Run) -> float:
    """The distance the user typed, even after a matched activity replaced it."""
    return run.manual_distance_km if run.manual_distance_km is not None else run.distance_km


class RunningShoe(Base):
    """User-defined, reusable shoe registry (extensible taxonomy)."""

    __tablename__ = "running_shoes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_running_shoes_user_name"),)


class RunningAccreditation(Base):
    """User-defined, reusable race accreditation registry (e.g. AIMS Certified)."""

    __tablename__ = "running_accreditations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_running_accreditations_user_name"),)


class RaceEvent(Base):
    __tablename__ = "race_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    race_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    distance_type: Mapped[str] = mapped_column(String(32), nullable=False, default="other")
    distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    organizer: Mapped[str | None] = mapped_column(String(200), nullable=True)
    bib_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    finish_time_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    position: Mapped[int | None] = mapped_column(Integer, nullable=True)
    medal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    certificate_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    event_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    photos: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    registered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    attended: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    skipped: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    shoe: Mapped[str | None] = mapped_column(String(80), nullable=True)
    accreditations: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Attached synced run (runs.id) and the values the race had before attaching, for detach.
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    finish_time_before_attach: Mapped[int | None] = mapped_column(Integer, nullable=True)
    attended_before_attach: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    skipped_before_attach: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class RunningSettings(Base):
    __tablename__ = "running_settings"
    __table_args__ = (UniqueConstraint("user_id", name="uq_running_settings_user"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    weekly_goal_km: Mapped[float] = mapped_column(Float, nullable=False, default=40.0)
    target_marathon_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    target_half_marathon_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    target_marathon_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
