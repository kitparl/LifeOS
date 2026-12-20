"""Keys that users create for themselves. Free of SDK imports, so it costs nothing while MCP is off."""

import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, get_or_404
from app.core.timezone import as_utc, utc_now

from .config import Grant
from .models import ChatGPTClient, UserKey
from .schemas import KeyCreate, KeyCreated, KeyInfo

KEY_PREFIX = "los_"
# The profile clock and timezone, which the assistant needs to resolve "today". Always granted, so not listed.
BASE_DOMAIN = "context"


async def find_grant(db: AsyncSession, digest: str) -> Grant | None:
    """Read on every request, so revoking a key takes effect at once in every worker."""
    row = (await db.execute(select(UserKey).where(UserKey.key_hash == digest))).scalar_one_or_none()
    if row is None or as_utc(row.expires_at) <= utc_now():
        return None
    return Grant(
        client_id=f"key:{row.id}",
        user_id=row.user_id,
        key_sha256=row.key_hash,
        expires_at=as_utc(row.expires_at),
        scopes=row.scopes.split(),
    )


def to_info(row: UserKey | ChatGPTClient) -> KeyInfo:
    scopes = row.scopes.split()
    return KeyInfo(
        id=row.id,
        name=row.name,
        domains=sorted({s.split(":")[0] for s in scopes} - {BASE_DOMAIN}),
        write=any(s.endswith(":write") for s in scopes),
        created_at=as_utc(row.created_at),
        expires_at=as_utc(row.expires_at),
    )


def selected_scopes(data: KeyCreate, grantable: dict[str, frozenset[str]]) -> set[str]:
    if set(data.domains) - (grantable.keys() - {BASE_DOMAIN}):
        raise BadRequestError("Unknown or unavailable access")
    scopes = set(grantable.get(BASE_DOMAIN, ()))
    for domain in data.domains:
        scopes |= {s for s in grantable[domain] if data.write or s.endswith(":read")}
    return scopes


class KeyService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_keys(self, user_id: str) -> list[KeyInfo]:
        query = select(UserKey).where(UserKey.user_id == user_id).order_by(UserKey.created_at.desc())
        return [to_info(row) for row in (await self.db.execute(query)).scalars()]

    async def create(self, user_id: str, data: KeyCreate, grantable: dict[str, frozenset[str]]) -> KeyCreated:
        scopes = selected_scopes(data, grantable)
        key = KEY_PREFIX + secrets.token_urlsafe(32)
        row = UserKey(
            user_id=user_id,
            name=data.name,
            key_hash=hashlib.sha256(key.encode()).hexdigest(),
            scopes=" ".join(sorted(scopes)),
            expires_at=utc_now() + timedelta(days=data.expires_in_days),
        )
        self.db.add(row)
        await self.db.flush()
        return KeyCreated(**to_info(row).model_dump(), key=key)

    async def revoke(self, user_id: str, key_id: str) -> None:
        query = select(UserKey).where(UserKey.id == key_id, UserKey.user_id == user_id)
        row = get_or_404((await self.db.execute(query)).scalar_one_or_none(), "Key not found")
        await self.db.delete(row)
        await self.db.flush()
