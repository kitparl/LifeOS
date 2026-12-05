"""Repository for pending_notifications outbox rows."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from sqlalchemy import and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timezone import utc_now
from app.modules.integrations.notifications.outbox_models import FAILED, PENDING, SENDING, SENT, PendingNotification
from app.modules.notifications.models import Notification


class OutboxRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def enqueue(
        self,
        user_id: str,
        text: str,
        *,
        channel: str = "telegram",
        parse_mode: str = "HTML",
        reply_markup: dict[str, Any] | None = None,
        notification_id: str | None = None,
    ) -> PendingNotification:
        row = PendingNotification(
            user_id=user_id,
            notification_id=notification_id,
            channel=channel,
            text=text,
            parse_mode=parse_mode,
            reply_markup_json=json.dumps(reply_markup) if reply_markup else None,
            status=PENDING,
        )
        self.db.add(row)
        await self.db.flush()
        return row

    async def fetch_dispatchable(self, *, limit: int = 50) -> list[PendingNotification]:
        result = await self.db.execute(
            select(PendingNotification)
            .where(
                and_(
                    PendingNotification.status == PENDING,
                    PendingNotification.attempts < PendingNotification.max_attempts,
                )
            )
            .order_by(PendingNotification.created_at.asc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def reserve(self, row: PendingNotification) -> bool:
        claim = await self.db.scalar(
            update(PendingNotification).where(
                PendingNotification.id == row.id,
                PendingNotification.status == PENDING,
            ).values(status=SENDING, dispatch_started_at=utc_now()).returning(PendingNotification.id)
        )
        await self.db.commit()
        return claim is not None

    async def mark_interrupted(self) -> None:
        # Delivery may already have reached Telegram. Leave retry to the user
        # when the worker disappeared before recording the provider's result.
        rows = await self.db.execute(
            update(PendingNotification).where(
                PendingNotification.status == SENDING,
                PendingNotification.dispatch_started_at < utc_now() - timedelta(minutes=5),
            ).values(status=FAILED, last_error="Delivery acknowledgment was interrupted")
            .returning(PendingNotification.notification_id, PendingNotification.user_id)
        )
        for notification_id, user_id in rows:
            if notification_id is not None:
                await self.db.execute(update(Notification).where(
                    Notification.id == notification_id, Notification.user_id == user_id,
                ).values(telegram_status=FAILED))
        await self.db.commit()

    async def _update_notification(self, row: PendingNotification, state: str) -> None:
        if row.notification_id:
            await self.db.execute(update(Notification).where(
                Notification.id == row.notification_id, Notification.user_id == row.user_id,
            ).values(telegram_status=state, telegram_sent=state == SENT))

    async def mark_sent(self, row: PendingNotification) -> None:
        row.status = SENT
        row.sent_at = utc_now()
        row.attempts += 1
        row.last_error = None
        await self._update_notification(row, SENT)
        await self.db.flush()

    async def mark_failed(self, row: PendingNotification, error: str) -> None:
        row.attempts += 1
        row.last_error = (error or "send failed")[:2000]
        row.status = FAILED if row.attempts >= row.max_attempts else PENDING
        if row.status == FAILED:
            await self._update_notification(row, FAILED)
        await self.db.flush()
