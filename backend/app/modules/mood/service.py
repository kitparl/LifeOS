from datetime import date
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timezone import safe_zone, utc_now
from app.modules.auth.repository import UserRepository
from app.modules.mood.repository import MoodRepository
from app.modules.mood.schemas import MoodResponse, MoodStats, MoodUpsert


class MoodService:
    def __init__(self, db: AsyncSession):
        self.repo = MoodRepository(db)
        self.users = UserRepository(db)

    async def _today(self, user_id: str) -> date:
        return utc_now().astimezone(safe_zone(await self.users.get_timezone(user_id), ZoneInfo("UTC"))).date()

    async def list_entries(
        self, user_id: str, days: int = 30, limit: int = 25, offset: int = 0
    ) -> tuple[list[MoodResponse], int]:
        entries, total = await self.repo.list_entries(
            user_id, await self._today(user_id), days=days, limit=limit, offset=offset
        )
        return [MoodResponse.model_validate(e) for e in entries], total

    async def get_today(self, user_id: str) -> MoodResponse | None:
        today = await self._today(user_id)
        entry = await self.repo.get_by_date(user_id, today)
        return MoodResponse.model_validate(entry) if entry else None

    async def upsert_today(self, user_id: str, data: MoodUpsert) -> MoodResponse:
        entry = await self.repo.upsert_today(user_id, data, await self._today(user_id))
        return MoodResponse.model_validate(entry)

    async def get_stats(self, user_id: str, days: int = 7) -> MoodStats:
        entries, _ = await self.repo.list_entries(user_id, await self._today(user_id), days=days, limit=None)
        if not entries:
            return MoodStats(
                days=days,
                avg_stress=0,
                avg_confidence=0,
                avg_motivation=0,
                avg_happiness=0,
                recent=[],
            )
        n = len(entries)
        return MoodStats(
            days=days,
            avg_stress=round(sum(e.stress for e in entries) / n, 1),
            avg_confidence=round(sum(e.confidence for e in entries) / n, 1),
            avg_motivation=round(sum(e.motivation for e in entries) / n, 1),
            avg_happiness=round(sum(e.happiness for e in entries) / n, 1),
            recent=[MoodResponse.model_validate(e) for e in entries[:days]],
        )
