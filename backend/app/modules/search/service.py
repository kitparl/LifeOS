from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.ai.service import AiService
from app.modules.calendar.models import CalendarEvent
from app.modules.communication.models import SpeakingPractice, WritingPractice
from app.modules.communication.vocabulary.models import UserVocabulary, Vocabulary
from app.modules.habits.models import Habit
from app.modules.journal.models import JournalEntry
from app.modules.qa.models import QAEntry
from app.modules.running.models import Run, manual_origin_clause, user_entered_distance_km
from app.modules.search.schemas import SearchResponse, SearchResultItem
from app.modules.tasks.models import Task
from app.modules.wishlist.models import WishlistItem


class SearchService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def search(
        self, user_id: str, query: str, limit: int = 25, offset: int = 0,
        *, modules: frozenset[str] | None = None,
    ) -> SearchResponse:
        q = query.strip()
        if not q:
            return SearchResponse(query=q, total=0, results=[])
        pattern = f"%{q}%"
        results: list[SearchResultItem] = []
        remaining_offset = offset
        total = 0

        async def fetch_page(statement, key):
            nonlocal remaining_offset, total
            count = await self.db.scalar(select(func.count()).select_from(statement.subquery())) or 0
            total += count
            if remaining_offset >= count:
                remaining_offset -= count
                return ()
            if len(results) == limit:
                return ()
            page = statement.order_by(key).offset(remaining_offset).limit(limit - len(results))
            remaining_offset = 0
            return (await self.db.execute(page)).scalars()

        async def add_task_rows():
            rows = await fetch_page(
                select(Task).where(
                    Task.user_id == user_id,
                    Task.deleted_at.is_(None),
                    or_(Task.title.ilike(pattern), Task.description.ilike(pattern)),
                ),
                Task.id,
            )
            for t in rows:
                results.append(
                    SearchResultItem(
                        module="tasks",
                        entity_type="task",
                        id=t.id,
                        title=t.title,
                        subtitle=t.status,
                        route=f"/tasks/{t.id}",
                    )
                )

        async def add_habit_rows():
            rows = await fetch_page(
                select(Habit).where(
                    Habit.user_id == user_id,
                    or_(Habit.name.ilike(pattern), Habit.description.ilike(pattern)),
                ),
                Habit.id,
            )
            for h in rows:
                results.append(
                    SearchResultItem(
                        module="habits",
                        entity_type="habit",
                        id=h.id,
                        title=h.name,
                        subtitle=h.frequency,
                        route=f"/habits/{h.id}",
                    )
                )

        async def add_run_rows():
            rows = await fetch_page(
                # Only runs the user logged by hand: synced data stays out of search.
                select(Run).where(Run.user_id == user_id, Run.notes.ilike(pattern), manual_origin_clause()),
                Run.id,
            )
            for r in rows:
                results.append(
                    SearchResultItem(
                        module="running",
                        entity_type="run",
                        id=r.id,
                        title=f"{user_entered_distance_km(r)} km run",
                        subtitle=str(r.run_date),
                        route=f"/running/{r.id}",
                    )
                )

        async def add_calendar_rows():
            rows = await fetch_page(
                select(CalendarEvent).where(
                    CalendarEvent.user_id == user_id,
                    or_(CalendarEvent.title.ilike(pattern), CalendarEvent.description.ilike(pattern)),
                ),
                CalendarEvent.id,
            )
            for e in rows:
                results.append(
                    SearchResultItem(
                        module="calendar",
                        entity_type="event",
                        id=e.id,
                        title=e.title,
                        subtitle=e.category,
                        route=f"/calendar/{e.id}",
                    )
                )

        async def add_journal_rows():
            rows = await fetch_page(
                select(JournalEntry).where(
                    JournalEntry.user_id == user_id,
                    or_(
                        JournalEntry.title.ilike(pattern),
                        JournalEntry.content.ilike(pattern),
                        JournalEntry.gratitude.ilike(pattern),
                    ),
                ),
                JournalEntry.id,
            )
            for j in rows:
                results.append(
                    SearchResultItem(
                        module="journal",
                        entity_type="entry",
                        id=j.id,
                        title=j.title or j.entry_type,
                        subtitle=str(j.entry_date),
                        route=f"/journal/{j.id}",
                    )
                )

        async def add_vocab_rows():
            rows = await fetch_page(
                select(Vocabulary)
                .join(UserVocabulary, UserVocabulary.vocabulary_id == Vocabulary.id)
                .where(
                    UserVocabulary.user_id == user_id,
                    UserVocabulary.accepted_at.is_not(None),
                    or_(Vocabulary.term.ilike(pattern), Vocabulary.simple_meaning.ilike(pattern)),
                ),
                Vocabulary.id,
            )
            for v in rows:
                results.append(
                    SearchResultItem(
                        module="communication",
                        entity_type="vocabulary",
                        id=v.id,
                        title=v.term,
                        subtitle=v.simple_meaning[:80] if v.simple_meaning else None,
                        route=f"/communication/vocabulary/{v.id}",
                    )
                )

        async def add_writing_rows():
            rows = await fetch_page(
                select(WritingPractice).where(
                    WritingPractice.user_id == user_id,
                    or_(WritingPractice.title.ilike(pattern), WritingPractice.content.ilike(pattern)),
                ),
                WritingPractice.id,
            )
            for w in rows:
                results.append(
                    SearchResultItem(
                        module="communication",
                        entity_type="writing",
                        id=w.id,
                        title=w.title,
                        subtitle=w.category,
                        route=f"/communication/writing/{w.id}",
                    )
                )

        async def add_speaking_rows():
            rows = await fetch_page(
                select(SpeakingPractice).where(
                    SpeakingPractice.user_id == user_id,
                    or_(SpeakingPractice.title.ilike(pattern), SpeakingPractice.prompt.ilike(pattern)),
                ),
                SpeakingPractice.id,
            )
            for s in rows:
                results.append(
                    SearchResultItem(
                        module="communication",
                        entity_type="speaking",
                        id=s.id,
                        title=s.title,
                        subtitle=s.category,
                        route=f"/communication/speaking/{s.id}",
                    )
                )

        async def add_qa_rows():
            rows = await fetch_page(
                select(QAEntry).where(
                    QAEntry.user_id == user_id,
                    QAEntry.deleted_at.is_(None),
                    or_(QAEntry.question.ilike(pattern), QAEntry.current_answer.ilike(pattern)),
                ),
                QAEntry.id,
            )
            for e in rows:
                results.append(
                    SearchResultItem(
                        module="qa",
                        entity_type="entry",
                        id=e.id,
                        title=e.question,
                        subtitle=e.current_answer[:80] if e.current_answer else None,
                        route=f"/qa/{e.id}",
                    )
                )

        async def add_wishlist_rows():
            rows = await fetch_page(
                select(WishlistItem).where(
                    WishlistItem.user_id == user_id,
                    or_(WishlistItem.title.ilike(pattern), WishlistItem.description.ilike(pattern)),
                ),
                WishlistItem.id,
            )
            for w in rows:
                results.append(
                    SearchResultItem(
                        module="wishlist",
                        entity_type="item",
                        id=w.id,
                        title=w.title,
                        subtitle=w.category,
                        route=f"/wishlist/{w.id}",
                    )
                )

        # Restrict before counting and pagination. Never leak totals from excluded domains.
        sources = {
            "tasks": add_task_rows, "habits": add_habit_rows, "running": add_run_rows,
            "calendar": add_calendar_rows, "journal": add_journal_rows, "vocabulary": add_vocab_rows,
            "writing": add_writing_rows, "speaking": add_speaking_rows, "qa": add_qa_rows,
            "wishlist": add_wishlist_rows,
        }
        for module, fetch in sources.items():
            if modules is None or module in modules:
                await fetch()

        return SearchResponse(query=q, total=total, results=results)

    async def semantic_search(
        self, user_id: str, query: str, limit: int = 25, offset: int = 0
    ) -> SearchResponse:
        q = query.strip()
        if not q:
            return SearchResponse(query=q, total=0, results=[])
        ai = AiService(self.db)
        rows = await ai.repo.list_for_user(user_id)
        if not rows:
            await ai.index(user_id)
            rows = await ai.repo.list_for_user(user_id)
        sources = await ai._retrieve(user_id, q, rows, limit=None)
        all_results = [
            SearchResultItem(
                module=s.source_type,
                entity_type=s.source_type,
                id=s.source_id,
                title=s.title,
                subtitle=s.snippet[:80] if s.snippet else None,
                route=s.route,
            )
            for s in sources
        ]
        if not all_results:
            return await self.search(user_id, q, limit=limit, offset=offset)
        total = len(all_results)
        return SearchResponse(
            query=q, total=total, results=all_results[offset : offset + limit]
        )
