from datetime import date, datetime

from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, new_id
from app.core.timezone import utc_now
from app.modules.habits.models import Habit
from app.modules.routines.models import Routine

GOAL_STATUSES = ("active", "completed", "archived")

goal_habits = Table(
    "life_goal_habits",
    Base.metadata,
    Column("goal_id", String(36), ForeignKey("life_goals.id", ondelete="CASCADE"), primary_key=True),
    Column("habit_id", String(36), ForeignKey("habits.id", ondelete="CASCADE"), primary_key=True),
)

goal_routines = Table(
    "life_goal_routines",
    Base.metadata,
    Column("goal_id", String(36), ForeignKey("life_goals.id", ondelete="CASCADE"), primary_key=True),
    Column("routine_id", String(36), ForeignKey("routines.id", ondelete="CASCADE"), primary_key=True),
)


class Goal(Base):
    """A goal with an ordered table of contents (items) and an optional self-reward."""

    __tablename__ = "life_goals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reward_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    reward_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reward_claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    items: Mapped[list["GoalItem"]] = relationship(
        "GoalItem",
        back_populates="goal",
        cascade="all, delete-orphan",
        order_by="GoalItem.order_index.asc()",
    )
    habits: Mapped[list[Habit]] = relationship("Habit", secondary=goal_habits, lazy="selectin")
    routines: Mapped[list[Routine]] = relationship("Routine", secondary=goal_routines, lazy="selectin")


class GoalItem(Base):
    """One entry in a goal's table of contents."""

    __tablename__ = "life_goal_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    goal_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("life_goals.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_done: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reward_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    reward_claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    goal: Mapped["Goal"] = relationship("Goal", back_populates="items")
