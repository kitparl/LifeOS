
from sqlalchemy import or_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import get_or_404
from app.modules.integrations.notifications.outbox_repository import OutboxRepository
from app.modules.notifications.models import Notification
from app.modules.notifications.repository import NotificationRepository
from app.modules.notifications.schemas import (
    NotificationCreate,
    NotificationResponse,
    NotificationSettingsResponse,
    NotificationSettingsUpdate,
    TelegramSendResponse,
)


class NotificationService:
    def __init__(self, db: AsyncSession):
        self.repo = NotificationRepository(db)

    async def list_notifications(
        self,
        user_id: str,
        unread_only: bool = False,
        limit: int = 25,
        offset: int = 0,
    ) -> tuple[list[NotificationResponse], int]:
        items, total = await self.repo.list_notifications(
            user_id, unread_only=unread_only, limit=limit, offset=offset
        )
        return [NotificationResponse.model_validate(n) for n in items], total

    async def create(self, user_id: str, data: NotificationCreate) -> NotificationResponse:
        n = await self.repo.create(user_id, data)
        return NotificationResponse.model_validate(n)

    async def mark_read(self, user_id: str, notification_id: str) -> NotificationResponse:
        n = get_or_404(await self.repo.get_by_id(user_id, notification_id), "Notification not found")
        updated = await self.repo.mark_read(n)
        return NotificationResponse.model_validate(updated)

    async def mark_all_read(self, user_id: str) -> None:
        await self.repo.mark_all_read(user_id)

    async def delete(self, user_id: str, notification_id: str) -> None:
        n = get_or_404(await self.repo.get_by_id(user_id, notification_id), "Notification not found")
        await self.repo.delete(n)

    async def get_settings(self, user_id: str) -> NotificationSettingsResponse:
        settings = await self.repo.get_settings(user_id)
        return NotificationSettingsResponse.model_validate(settings)

    async def update_settings(
        self, user_id: str, data: NotificationSettingsUpdate
    ) -> NotificationSettingsResponse:
        settings = await self.repo.update_settings(user_id, data)
        return NotificationSettingsResponse.model_validate(settings)

    async def send_telegram(self, user_id: str, notification_id: str) -> TelegramSendResponse:
        n = get_or_404(await self.repo.get_by_id(user_id, notification_id), "Notification not found")

        from app.modules.integrations.notifications.notifier_registry import build_user_notifier

        notifier = await build_user_notifier(self.repo.db, user_id, provider="telegram")
        if notifier is None:
            return TelegramSendResponse(sent=False, detail="Telegram not configured")

        claimed = await self.repo.db.scalar(update(Notification).where(
            Notification.id == n.id, Notification.user_id == user_id,
            Notification.telegram_sent.is_(False),
            or_(Notification.telegram_status.is_(None), Notification.telegram_status == "failed"),
        ).values(telegram_status="queued").returning(Notification.id))
        if claimed is None:
            if n.telegram_sent:
                return TelegramSendResponse(sent=True, detail="Telegram message already sent")
            return TelegramSendResponse(sent=False, queued=True, detail="Telegram delivery already queued")

        await OutboxRepository(self.repo.db).enqueue(user_id, n.message, parse_mode="", notification_id=n.id)
        return TelegramSendResponse(sent=False, queued=True, detail="Telegram delivery queued")
