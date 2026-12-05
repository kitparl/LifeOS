import csv
import io
import json
from typing import Any

from fastapi.responses import Response
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.modules.calendar.models import CalendarEvent
from app.modules.communication.vocabulary.models import UserVocabulary, Vocabulary
from app.modules.files.models import FileRecord
from app.modules.finance.models import (
    FinanceBudget,
    FinanceRecurring,
    FinanceTransaction,
    Loan,
    LoanEMI,
    LoanPartPayment,
)
from app.modules.habits.models import Habit, HabitLog
from app.modules.health.models import HealthDay, HealthMeasurement
from app.modules.journal.models import JournalEntry
from app.modules.knowledge_notes.models import KnowledgeChapter, KnowledgeSection, KnowledgeSubject
from app.modules.mood.models import MoodEntry
from app.modules.planner.models import PlannerNode
from app.modules.qa.models import QAEntry
from app.modules.running.models import RaceEvent, Run
from app.modules.sticky_notes.models import StickyNote
from app.modules.tasks.models import Task
from app.modules.travel.models import (
    TravelAdventure,
    TravelAdventureWaypoint,
    TravelItineraryDay,
    TravelItineraryItem,
    TravelJournalEntry,
    TravelPhoto,
    TravelPlace,
    TravelRoute,
    TravelRouteWaypoint,
    TravelTrip,
    TravelTripPlace,
)
from app.modules.wishlist.models import WishlistItem

EXPORT_MODULES = (
    "tasks",
    "habits",
    "runs",
    "journal",
    "calendar",
    "qa",
    "wishlist",
    "vocabulary",
    "finance",
    "planner",
    "knowledge_notes",
    "mood",
    "files",
    "travel",
    "health",
    "sticky_notes",
    "all",
)

_TABLE_EXPORTS = {
    "finance": (FinanceTransaction, FinanceBudget, FinanceRecurring, Loan, LoanEMI, LoanPartPayment),
    "planner": (PlannerNode,),
    "knowledge_notes": (KnowledgeSubject, KnowledgeChapter, KnowledgeSection),
    "mood": (MoodEntry,),
    "files": (FileRecord,),
    "travel": (
        TravelPlace, TravelTrip, TravelTripPlace, TravelItineraryDay, TravelItineraryItem,
        TravelRoute, TravelRouteWaypoint, TravelAdventure, TravelAdventureWaypoint, TravelPhoto, TravelJournalEntry,
    ),
    "health": (HealthDay, HealthMeasurement),
    "sticky_notes": (StickyNote,),
}


class ExportService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def _table_rows(self, user_id: str, models: tuple) -> list[dict[str, Any]]:
        rows = []
        for model in models:
            table = inspect(model).local_table
            # File bytes and internal storage locators belong to the file backup, not this export.
            columns = [c for c in table.c if c.name not in {"user_id", "storage_key", "storage_backend"}]
            query = select(*columns)
            if "user_id" in table.c:
                query = query.where(table.c.user_id == user_id)
            elif model in (LoanEMI, LoanPartPayment):
                query = query.where(table.c.loan_id.in_(select(Loan.id).where(Loan.user_id == user_id)))
            elif model is TravelItineraryItem:
                days = select(TravelItineraryDay.id).where(
                    TravelItineraryDay.trip_id.in_(select(TravelTrip.id).where(TravelTrip.user_id == user_id))
                )
                query = query.where(table.c.day_id.in_(days))
            else:
                owner, column = {
                    HabitLog: (Habit, "habit_id"),
                    TravelTripPlace: (TravelTrip, "trip_id"),
                    TravelItineraryDay: (TravelTrip, "trip_id"),
                    TravelRouteWaypoint: (TravelRoute, "route_id"),
                    TravelAdventureWaypoint: (TravelAdventure, "adventure_id"),
                }[model]
                query = query.where(table.c[column].in_(select(owner.id).where(owner.user_id == user_id)))
            if "deleted_at" in table.c:
                query = query.where(table.c.deleted_at.is_(None))
            ordered = query.order_by(*table.primary_key.columns)
            rows.extend({"record_type": table.name, **dict(row)} for row in (await self.db.execute(ordered)).mappings())
        return rows

    async def _rows_for_module(self, user_id: str, module: str) -> list[dict[str, Any]]:
        if module in _TABLE_EXPORTS:
            return await self._table_rows(user_id, _TABLE_EXPORTS[module])
        if module == "tasks":
            result = await self.db.execute(select(Task).where(Task.user_id == user_id, Task.deleted_at.is_(None)))
            return [
                {
                    "id": t.id,
                    "title": t.title,
                    "status": t.status,
                    "priority": t.priority,
                    "due_date": str(t.due_date) if t.due_date else None,
                }
                for t in result.scalars().all()
            ]
        if module == "habits":
            result = await self.db.execute(select(Habit).where(Habit.user_id == user_id))
            return [
                {"id": h.id, "name": h.name, "frequency": h.frequency, "is_active": h.is_active}
                for h in result.scalars().all()
            ]
        if module == "runs":
            result = await self.db.execute(select(Run).where(Run.user_id == user_id))
            return [
                {
                    "id": r.id,
                    "run_date": str(r.run_date),
                    "distance_km": r.distance_km,
                    "duration_seconds": r.duration_seconds,
                }
                for r in result.scalars().all()
            ]
        if module == "journal":
            result = await self.db.execute(select(JournalEntry).where(JournalEntry.user_id == user_id))
            return [
                {
                    "id": j.id,
                    "entry_date": str(j.entry_date),
                    "entry_type": j.entry_type,
                    "title": j.title,
                    "content": j.content,
                }
                for j in result.scalars().all()
            ]
        if module == "calendar":
            result = await self.db.execute(select(CalendarEvent).where(CalendarEvent.user_id == user_id))
            return [
                {
                    "id": e.id,
                    "title": e.title,
                    "starts_at": e.starts_at.isoformat(),
                    "category": e.category,
                }
                for e in result.scalars().all()
            ]
        if module == "qa":
            result = await self.db.execute(
                select(QAEntry).where(QAEntry.user_id == user_id, QAEntry.deleted_at.is_(None))
            )
            return [
                {
                    "id": e.id,
                    "question": e.question,
                    "answer": e.current_answer,
                    "tags": e.tags_json,
                    "is_deep_personal": e.is_deep_personal,
                }
                for e in result.scalars().all()
            ]
        if module == "wishlist":
            result = await self.db.execute(select(WishlistItem).where(WishlistItem.user_id == user_id))
            return [
                {
                    "id": w.id,
                    "title": w.title,
                    "category": w.category,
                    "target_year": w.target_year,
                    "achieved_date": w.achieved_date.isoformat() if w.achieved_date else None,
                    "status": w.status,
                    "priority": w.priority,
                }
                for w in result.scalars().all()
            ]
        if module == "vocabulary":
            result = await self.db.execute(
                select(UserVocabulary, Vocabulary)
                .join(Vocabulary, Vocabulary.id == UserVocabulary.vocabulary_id)
                .where(UserVocabulary.user_id == user_id, UserVocabulary.accepted_at.is_not(None))
            )
            return [
                {
                    "id": uv.vocabulary_id,
                    "word": v.term,
                    "meaning": v.simple_meaning,
                    "mastery": uv.mastery_level,
                }
                for uv, v in result.all()
            ]
        raise NotFoundError("Unknown export module")

    async def export(self, user_id: str, module: str, fmt: str) -> Response:
        if module not in EXPORT_MODULES:
            raise NotFoundError("Unknown export module")
        if fmt not in ("json", "csv"):
            raise BadRequestError("Format must be json or csv")
        if module == "all" and fmt == "csv":
            raise BadRequestError("Use json format for all-modules export",)

        if module == "all":
            payload = {
                "_manifest": {
                    "format_version": 1,
                    "modules": [name for name in EXPORT_MODULES if name != "all"],
                    "includes_file_bytes": False,
                    "additional_collections": ["habit_logs", "race_events"],
                }
            }
            for m in EXPORT_MODULES:
                if m == "all":
                    continue
                payload[m] = await self._rows_for_module(user_id, m)
            payload["habit_logs"] = await self._table_rows(user_id, (HabitLog,))
            payload["race_events"] = await self._table_rows(user_id, (RaceEvent,))
            rows = None
        else:
            payload = None
            rows = await self._rows_for_module(user_id, module)

        filename = f"lifeos-{module}.{fmt}"
        if fmt == "json":
            content = json.dumps(payload if module == "all" else rows, indent=2, default=str)
            return Response(
                content=content,
                media_type="application/json",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'},
            )

        buffer = io.StringIO()
        if not rows:
            writer = csv.writer(buffer)
            writer.writerow(["empty"])
        else:
            fieldnames = list(dict.fromkeys(field for row in rows for field in row))
            writer = csv.DictWriter(buffer, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows({
                key: f"'{value}" if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value
                for key, value in row.items()
            } for row in rows)
        return Response(
            content=buffer.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
