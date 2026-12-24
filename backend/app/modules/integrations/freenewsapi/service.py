"""BYOK config (several keys, failover order), connection test and key resolution for the FreeNewsAPI news provider."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.core.timezone import utc_now
from app.modules.auth.models import User
from app.modules.integrations.common import last_test_ok, load_api_keys, mask_secret, serialize_api_keys
from app.modules.integrations.models import IntegrationConnection
from app.modules.integrations.repository import IntegrationRepository
from app.modules.integrations.schemas import (
    IntegrationUpdate,
    NewsProviderConfigStatus,
    NewsProviderConfigUpdate,
    NewsProviderKeyStatus,
    NewsProviderTestResponse,
)
from app.modules.news import key_pool
from app.modules.news.client import FreeNewsClient, NewsApiError

PROVIDER = "freenewsapi"
DISPLAY_NAME = "FreeNewsAPI"
MAX_KEYS = 5


class FreeNewsApiIntegrationService:
    def __init__(self, db: AsyncSession):
        self.repo = IntegrationRepository(db)

    async def _get_or_create(self, user_id: str) -> IntegrationConnection:
        return await self.repo.get_or_create(user_id, PROVIDER, DISPLAY_NAME)

    async def api_keys_for(self, user_id: str | None, settings: Settings) -> list[str]:
        """Keys to try, in order: the user's enabled keys, keys an admin shares publicly, then the server-wide
        fallback. `user_id` is None for anonymous visitors. Empty when not connected."""
        connections = await self.repo.list_public_by_provider(PROVIDER)
        if user_id is not None:
            own = await self.repo.get_by_provider(user_id, PROVIDER)
            if own is not None and own.enabled:
                connections.insert(0, own)
        keys = [k for conn in connections for k in load_api_keys(conn.config_json, label=PROVIDER)]
        fallback = settings.freenews_api_key.strip()
        if fallback:
            keys.append(fallback)
        return list(dict.fromkeys(keys))

    async def _is_admin(self, user_id: str) -> bool:
        user = await self.repo.db.get(User, user_id)
        return user is not None and user.is_admin

    async def status(self, user_id: str) -> NewsProviderConfigStatus:
        conn = await self._get_or_create(user_id)
        keys = load_api_keys(conn.config_json, label=PROVIDER)
        return NewsProviderConfigStatus(
            connection_id=conn.id,
            enabled=conn.enabled,
            status=conn.status,
            configured=bool(keys),
            keys=[self._key_status(k) for k in keys],
            last_tested_at=conn.last_sync_at,
            last_test_ok=last_test_ok(conn.status),
            public_access=conn.public_access,
            can_share=await self._is_admin(user_id),
        )

    @staticmethod
    def _key_status(key: str) -> NewsProviderKeyStatus:
        parked = key_pool.parked(key)
        quota = key_pool.quota(key)
        return NewsProviderKeyStatus(
            id=key_pool.fingerprint(key),
            masked=mask_secret(key),
            state=parked.state if parked else "ok",
            retry_at=parked.until if parked else None,
            quota_remaining=quota.remaining if quota else None,
            quota_limit=quota.limit if quota else None,
            quota_renews_at=key_pool.next_quota_renewal(utc_now()) if quota else None,
        )

    async def save(self, user_id: str, data: NewsProviderConfigUpdate) -> NewsProviderConfigStatus:
        """Add a key (a non-blank `api_key`, appended last) and/or toggle `enabled` / `public_access`."""
        if not data.model_fields_set:
            raise BadRequestError("No fields to update")
        if data.public_access is not None and not await self._is_admin(user_id):
            raise ForbiddenError("Only an admin can change public access")
        conn = await self._get_or_create(user_id)
        new_key = (data.api_key or "").strip()
        update = IntegrationUpdate()
        keys = load_api_keys(conn.config_json, label=PROVIDER)
        key_added = bool(new_key) and new_key not in keys
        if key_added:
            if len(keys) >= MAX_KEYS:
                raise BadRequestError(f"You can add up to {MAX_KEYS} keys")
            update.config_json = serialize_api_keys([*keys, new_key])
        if data.enabled is not None:
            update.enabled = data.enabled
        elif new_key:
            update.enabled = True
        if data.public_access is not None:
            conn.public_access = data.public_access
        updated = await self.repo.update(conn, update)
        if key_added:
            # A new key has not been verified yet.
            updated.status = "disconnected"
            updated.last_sync_at = None
            await self.repo.db.flush()
        return await self.status(user_id)

    async def remove_key(self, user_id: str, key_id: str) -> NewsProviderConfigStatus:
        conn = await self._get_or_create(user_id)
        keys = load_api_keys(conn.config_json, label=PROVIDER)
        remaining = [k for k in keys if key_pool.fingerprint(k) != key_id]
        if len(remaining) == len(keys):
            raise NotFoundError("Key not found")
        await self.repo.update(conn, IntegrationUpdate(config_json=serialize_api_keys(remaining)))
        return await self.status(user_id)

    @staticmethod
    async def _check_key(key: str) -> str | None:
        """One search with this key, ignoring any cooldown. None when it works, else "<masked>: <reason>"."""
        key_pool.clear(key)
        try:
            await FreeNewsClient([key]).search({"size": 1})
        except NewsApiError as exc:
            return f"{mask_secret(key)}: {exc}"
        return None

    async def test_key(self, user_id: str, key_id: str) -> NewsProviderTestResponse:
        """Check a single stored key (and refresh its quota reading)."""
        conn = await self._get_or_create(user_id)
        key = next(
            (k for k in load_api_keys(conn.config_json, label=PROVIDER) if key_pool.fingerprint(k) == key_id), None
        )
        if key is None:
            raise NotFoundError("Key not found")
        failure = await self._check_key(key)
        if failure is not None:
            return NewsProviderTestResponse(ok=False, detail=failure)
        quota = key_pool.quota(key)
        left = f" · {quota.remaining:,} of {quota.limit:,} requests left" if quota else ""
        return NewsProviderTestResponse(ok=True, detail=f"{mask_secret(key)} is active{left}")

    async def test(self, user_id: str) -> NewsProviderTestResponse:
        """Verify every stored key with one search each (this also re-evaluates keys that were parked)."""
        conn = await self._get_or_create(user_id)
        keys = load_api_keys(conn.config_json, label=PROVIDER)
        if not keys:
            return NewsProviderTestResponse(ok=False, detail="FreeNewsAPI key not configured")
        failures = [failure for key in keys if (failure := await self._check_key(key)) is not None]
        working = len(keys) - len(failures)
        if working:
            conn.status = "connected"
            conn.last_sync_at = utc_now()
        else:
            conn.status = "error"
        await self.repo.db.flush()
        if not failures:
            return NewsProviderTestResponse(
                ok=True, detail="FreeNewsAPI key verified" if len(keys) == 1 else f"All {len(keys)} keys verified"
            )
        return NewsProviderTestResponse(
            ok=working > 0, detail=(f"{working} of {len(keys)} keys working. " if working else "") + " ".join(failures)
        )
